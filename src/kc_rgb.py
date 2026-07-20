"""Keychron KC_RGB (0xA8) protocol — reverse-engineered from Keychron Launcher bundle.

Packet: 32-byte raw HID report on usage_page 0xFF60 / usage 0x61.
  [0xA8, subcmd, ...args]

Subcommands:
  1  Version
  2  SaveLedConf        (persist to flash — avoid in animation loops)
  5  LedCount           -> resp[3] = count
  6  LedNumber          [0xA8,6,row,255,255,255] -> resp[3:26] = led idx per col (255 = none)
  7  GetEffect          -> resp[3] = current effect id
  8  SetEffect          [0xA8,8,effect_id]   (23 = per-key mode)
  9  GetLedColor        [0xA8,9,start,count] -> resp[3:] HSV triplets
  10 SetLedColor        [0xA8,10,start,count, h,s,v * count]  (max 9 LEDs/packet)

HSV channels are 0-255 each (h = hue/360*255).
"""
import hid

VID = 0x3434  # Keychron
RAW_USAGE_PAGE, RAW_USAGE = 0xFF60, 0x61
REPORT_LEN = 32
KC_RGB = 0xA8

CMD_VERSION = 1
CMD_SAVE = 2
CMD_LED_COUNT = 5
CMD_LED_NUMBER = 6
CMD_GET_EFFECT = 7
CMD_SET_EFFECT = 8
CMD_GET_LED_COLOR = 9
CMD_SET_LED_COLOR = 10

EFFECT_PER_KEY = 23


class KeychronRGB:
    """Opens a Keychron keyboard's raw HID channel.

    pid=None auto-detects: tries every connected Keychron (VID 0x3434) that
    exposes the raw channel and picks the first one answering KC_RGB LedCount.
    Set KC_PRODUCT env (substring of the product name, e.g. "Q65") to prefer
    a specific board when several are connected.
    """

    def __init__(self, vid=VID, pid=None):
        import os
        prefer = os.environ.get("KC_PRODUCT", "")
        if not prefer:
            try:
                cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   ".kc_product")
                with open(cfg) as f:
                    prefer = f.read().strip()
            except OSError:
                pass
        cands = [d for d in hid.enumerate(vid, pid or 0)
                 if d["usage_page"] == RAW_USAGE_PAGE and d["usage"] == RAW_USAGE]
        if prefer:
            cands.sort(key=lambda d: 0 if prefer.lower() in
                       (d.get("product_string") or "").lower() else 1)
        self.dev = None
        self.product = None
        for d in cands:
            name = d.get("product_string") or ""
            preferred = bool(prefer) and prefer.lower() in name.lower()
            try:
                dev = hid.device()
                dev.open_path(d["path"])
                self.dev = dev
                # a busy device (another client streaming) can miss the probe
                # reply, so a name-preferred match is trusted regardless
                if preferred or self._xfer([KC_RGB, CMD_LED_COUNT], timeout_ms=500):
                    self.product = name
                    break
                dev.close()
                self.dev = None
            except OSError:
                self.dev = None
        if self.dev is None:
            raise RuntimeError("no Keychron with a responding KC_RGB channel found")

    def close(self):
        self.dev.close()

    def _xfer(self, payload, expect=None, timeout_ms=1000):
        buf = bytes([0x00]) + bytes(payload).ljust(REPORT_LEN, b"\x00")
        self.dev.write(buf)
        # Launcher may be chatting on the same channel; skim a few reports
        # until one matches our command echo.
        expect = expect if expect is not None else payload[:2]
        for _ in range(8):
            resp = bytes(self.dev.read(REPORT_LEN, timeout_ms=timeout_ms))
            if not resp:
                break
            if resp[0] == expect[0] and resp[1] == expect[1]:
                return resp
        return b""

    def send_nowait(self, payload):
        buf = bytes([0x00]) + bytes(payload).ljust(REPORT_LEN, b"\x00")
        self.dev.write(buf)

    def led_count(self):
        r = self._xfer([KC_RGB, CMD_LED_COUNT])
        return r[3] if r else None

    def led_numbers_row(self, row):
        r = self._xfer([KC_RGB, CMD_LED_NUMBER, row, 255, 255, 255])
        if not r:
            return []
        return [(-1 if b == 255 else b) for b in r[3:26]]

    def led_matrix(self, max_rows=10):
        rows = []
        for row in range(max_rows):
            m = self.led_numbers_row(row)
            if not m or all(v == -1 for v in m):
                break
            rows.append(m)
        return rows

    def get_effect(self):
        # VIA custom_get_value: channel 3 (rgb_matrix), value 2 (effect)
        r = self._xfer([0x08, 3, 2])
        return r[3] if r else None

    def set_effect(self, effect_id):
        # VIA custom_set_value: channel 3 (rgb_matrix), value 2 (effect).
        # RAM only — persists across replug only if save() is called.
        self._xfer([0x07, 3, 2, effect_id])

    def save(self):
        self._xfer([KC_RGB, CMD_SAVE])

    def set_led_colors(self, start, hsv_list, wait_ack=True):
        """hsv_list: list of (h,s,v) 0-255 tuples, max 9."""
        assert len(hsv_list) <= 9
        payload = [KC_RGB, CMD_SET_LED_COLOR, start, len(hsv_list)]
        for h, s, v in hsv_list:
            payload += [h, s, v]
        if wait_ack:
            self._xfer(payload)
        else:
            self.send_nowait(payload)

    def fill(self, hsv, count):
        for start in range(0, count, 9):
            n = min(9, count - start)
            self.set_led_colors(start, [hsv] * n)

    def set_frame(self, hsv_frame, wait_ack=False):
        """hsv_frame: full list of (h,s,v) per led index."""
        for start in range(0, len(hsv_frame), 9):
            chunk = hsv_frame[start:start + 9]
            self.set_led_colors(start, chunk, wait_ack=wait_ack)
