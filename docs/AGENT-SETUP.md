# Agent setup guide

> **You are an AI coding agent** (Claude Code or similar) and your user asked you to
> set up their Keychron keyboard as an AI status lamp. Follow these steps in order.
> Ask the user only the questions marked **ASK** — decide everything else yourself.
> This guide assumes macOS or Linux with Python 3.9+.

## 0. Prerequisites check

```bash
python3 --version                  # 3.9+
system_profiler SPUSBDataType 2>/dev/null | grep -i keychron || lsusb 2>/dev/null | grep -i 3434
```

A Keychron keyboard must be connected via **USB cable** (the raw HID channel is not
available over Bluetooth on most boards). If none is found, stop and tell the user.

On Linux, HID access may need a udev rule; if `hid.enumerate` later returns nothing,
create `/etc/udev/rules.d/99-keychron.rules` with
`KERNEL=="hidraw*", ATTRS{idVendor}=="3434", MODE="0666"`, then reload udev and replug.

## 1. Install

```bash
git clone https://github.com/woohoyang-oss/keychron-status-alert ~/keychron-status-alert
cd ~/keychron-status-alert
python3 -m venv .venv && .venv/bin/pip install --quiet hidapi
```

## 2. Detect the keyboard and its LED layout

```bash
.venv/bin/python examples/probe.py
```

This prints the connected board(s), the VIA protocol version, LED count, and the
row → LED-index matrix. If **multiple Keychron boards** are connected, **ASK** the
user which one is the indicator, then write a distinguishing substring of its product
name into the target file:

```bash
echo "Q65" > src/.kc_product        # example — use the user's board
```

## 3. Choose the indicator zone

**ASK** the user which keys should act as status lights. Suggest options based on the
probed matrix, e.g. "number row 1–0" (a popular choice — some users fit transparent
keycaps there), "F-row", or "whole board". Then translate the chosen keys to LED
indices using the matrix from step 2 and write them:

```bash
echo '{"leds": [1,2,3,4,5,6,7,8,9,10]}' > src/.kc_zone.json   # example: number row
```

Sanity-check the mapping by lighting the zone once and asking the user to confirm the
right keys lit up (off-by-one at row edges is common — knobs/badges occupy columns):

```bash
.venv/bin/python - <<'EOF'
import sys, time; sys.path.insert(0, "src")
from kc_rgb import KeychronRGB, EFFECT_PER_KEY
import json
zone = json.load(open("src/.kc_zone.json"))["leds"]
kb = KeychronRGB(); kb.set_effect(EFFECT_PER_KEY); time.sleep(0.2)
total = kb.led_count()
frame = [(0,0,0)] * total
for i in zone: frame[i] = (85,255,255)
kb.set_frame(frame, wait_ack=True); kb.close()
print("zone lit green — ask the user to confirm")
EOF
```

If the wrong keys lit, shift the indices and repeat.

## 4. Register the hooks

Merge the five hook entries from
[`examples/claude-hooks.example.json`](../examples/claude-hooks.example.json) into the
user's `~/.claude/settings.json`, replacing `/path/to/keychron-status-alert` with the
actual clone path.

Rules:
- **Read the existing file first and merge** — never overwrite other settings or
  existing hooks; append to an event's array if it already exists.
- Back up the file before editing (`cp settings.json settings.json.bak`).
- Validate afterwards: `jq . ~/.claude/settings.json > /dev/null && echo OK`.

## 5. Verify end-to-end

```bash
echo '{"session_id":"setup-test"}' | .venv/bin/python src/kb_status.py event busy
sleep 3   # user should see key 1 blinking yellow
echo '{"session_id":"setup-test"}' | .venv/bin/python src/kb_status.py event done
sleep 2   # key 1 turns solid green
echo '{"session_id":"setup-test"}' | .venv/bin/python src/kb_status.py end
```

Confirm with the user that they saw yellow-blink → green. Then tell them:

- Hooks take effect for **new sessions** (or after the current session reloads its
  settings). Sessions started before setup won't light up until restarted.
- States: yellow blink = working · orange blink = **waiting for approval** ·
  solid green = done · red blink = error · dark = no session.
- Session *n* maps to zone key *n*; up to as many concurrent sessions as zone keys.
- The daemon starts automatically on the first hook event; no login item needed.
  To stop everything: `pkill -f kb_status.py` (the keyboard returns to its own
  lighting after replug).

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Nothing lights up ever | Board on Bluetooth → use USB cable; or wrong board targeted → check `src/.kc_product` |
| Worked, then died after the keyboard slept | Expected firmware behavior; the daemon re-asserts within 10 s — if not, `pkill -f kb_status.py` and trigger any hook event |
| Wrong keys light | Fix indices in `src/.kc_zone.json` (see step 3) |
| Hooks never fire | User must restart their agent session so the new settings load |
| Q: does it clash with Keychron Launcher? | The web Launcher can stay open; both sides tolerate shared access, but close the tab during long animations |
