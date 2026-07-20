"""Keychron raw HID probe — read-only VIA/KC_RGB protocol checks."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "src"))
import sys
import hid

VID, PID = 0x3434, 0  # PID 0 = match any Keychron
RAW_USAGE_PAGE, RAW_USAGE = 0xFF60, 0x61
REPORT_LEN = 32

def find_raw_path():
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == RAW_USAGE_PAGE and d["usage"] == RAW_USAGE:
            return d["path"]
    return None

def xfer(dev, payload):
    buf = bytes([0x00]) + bytes(payload).ljust(REPORT_LEN, b"\x00")
    dev.write(buf)
    resp = dev.read(REPORT_LEN, timeout_ms=1000)
    return bytes(resp)

def main():
    print("== Keychron HID interfaces ==")
    for d in hid.enumerate(VID, PID):
        print(f"  usage_page=0x{d['usage_page']:04X} usage=0x{d['usage']:02X} "
              f"iface={d['interface_number']} product={d['product_string']!r}")

    path = find_raw_path()
    if not path:
        print("raw HID (0xFF60/0x61) interface not found")
        sys.exit(1)

    dev = hid.device()
    dev.open_path(path)
    try:
        # VIA: 0x01 = get_protocol_version
        r = xfer(dev, [0x01])
        print(f"\nget_protocol_version -> {r.hex(' ')}")
        if r and r[0] == 0x01:
            ver = (r[1] << 8) | r[2]
            print(f"  VIA protocol version: {ver} (0x{ver:04X})")

        # VIA: 0x02 get_keyboard_value / 0x01 uptime
        r = xfer(dev, [0x02, 0x01])
        print(f"get_keyboard_value(uptime) -> {r.hex(' ')}")

        # VIA v12: 0x08 lighting_get_value? -> skip writes; try
        # custom get: 0x08 = id_custom_get_value (channel probing, read-only)
        for channel in (0, 1, 2, 3):
            r = xfer(dev, [0x08, channel, 0x01])
            print(f"custom_get_value(ch={channel}, val=1) -> {r.hex(' ')}")
    finally:
        dev.close()

if __name__ == "__main__":
    main()
