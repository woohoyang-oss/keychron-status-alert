# Keychron per-key RGB protocol (as used by Launcher)

Recovered by analyzing the Keychron Launcher web bundle (launcher.keychron.com) and
validated against stock firmware on three boards (72 / 100 / 4 LEDs). Keychron HQ can
treat this as an external confirmation of what their firmware already ships — nothing
here requires a firmware change.

## Transport

- USB HID vendor interface: usage page `0xFF60`, usage `0x61` (QMK raw HID), VID `0x3434`
- 32-byte reports; requests are echoed in the first bytes of the response
- Coexists with the standard VIA protocol (v12) on the same channel

## Command groups (byte 0)

| Byte | Group |
|---|---|
| `0x07` / `0x08` / `0x09` | VIA custom channel set / get / save |
| `0xA7` | KC_MISC |
| `0xA8` | **KC_RGB** (per-key color buffer) |
| `0xA9` | KC_HE (Hall Effect) |
| `0xAB` | KC_FACTORY |
| `0xAC` | KC_SCREEN |

## KC_RGB (0xA8) subcommands

| Sub | Name | Request | Response / notes |
|---|---|---|---|
| 1 | Version | `[A8 01]` | |
| 2 | SaveLedConf | `[A8 02]` | persists color buffer to flash — **never call in animation loops** |
| 5 | LedCount | `[A8 05]` | `resp[3]` = LED count |
| 6 | LedNumber | `[A8 06 row FF FF FF]` | `resp[3..25]` = LED index per column, `0xFF` = no LED |
| 7 / 8 | Get/SetEffect | | **unreliable on newer boards — use the VIA channel instead (below)** |
| 9 | GetLedColor | `[A8 09 start count]` | HSV triplets from `resp[3]` |
| 10 | SetLedColor | `[A8 0A start count h s v …]` | max **9 LEDs per packet**, HSV each 0–255; RAM-only until SaveLedConf |

## Effect (lighting mode) control — VIA custom channel

Channel 3 = rgb_matrix; value ids: 1 brightness, 2 effect, 3 speed, 4 color.

```
set effect : [0x07, 3, 2, effect_id]
get effect : [0x08, 3, 2]            -> resp[3]
save       : [0x09, 3]               (flash write)
effect_id 23 = per-key ("custom") mode — SetLedColor colors are displayed only in this mode
```

## Quirks & pitfalls (measured, not speculative)

| Quirk | Detail | Productization suggestion |
|---|---|---|
| Per-key **V (brightness) is ignored** | only H/S are rendered; global brightness applies | honor V in per-key mode, or document; host-side workaround is temporal dithering (200+ fps is achievable) |
| **Sleep/replug reverts** unsaved effect | board wakes into the *saved* preset, silently disabling per-key output | an "indicator overlay" that survives power states (see integration doc) — until then hosts must re-assert periodically |
| KC_RGB SetEffect ACKs but does nothing on newer boards | effect must be set via VIA channel 3 | unify or document |
| Shared-channel contention | Launcher tab + host tool see each other's responses | hosts must filter responses by command echo; an official daemon would arbitrate |
| Flash wear | SaveLedConf / VIA save write flash | RAM-only updates for live control (as this repo does) |

## Throughput

100-LED full-frame updates (12 packets) sustain **~215 fps** on an 8K-polling board —
ample headroom for animation, dithering, and sub-frame effects from the host.

## Device discovery

Enumerate HID devices with VID `0x3434`, usage page `0xFF60`, usage `0x61`; probe with
LedCount. Note that multiple Keychron boards may be connected simultaneously — see
`src/kc_rgb.py` for a product-name preference scheme.
