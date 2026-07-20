# keychron-status-alert

**Turn any Keychron keyboard's RGB into an AI-agent status lamp — no firmware modification, no driver.**

<p align="center">
  <img src="docs/assets/how-it-works.svg" alt="How it works: agent lifecycle hooks → state files → renderer daemon → per-key RGB over raw HID; session n lights zone key n (yellow working, orange pending approval, green done, red error)" width="920">
</p>

<p align="center">
  <img src="docs/assets/status-lamp-q65.jpg" alt="Keychron Q65 Max with transparent keycaps on the number row acting as per-session status lights" width="520">
  <br>
  <sub>Live on a Q65 Max — transparent keycaps on the number row, one key per agent session.</sub>
</p>

While an AI coding agent (Claude Code, Codex CLI, Gemini CLI…) works in the background,
its lifecycle state is mirrored onto the keyboard's per-key RGB over the stock firmware's
raw HID channel — the same channel Keychron Launcher already uses:

| Agent state | Indicator |
|---|---|
| Working | 🟡 Yellow blinking |
| **Pending approval / needs input** | 🟠 Orange blinking |
| Task complete | 🟢 Solid green |
| Turn failed (error) | 🔴 Red blinking |
| No session | Off |

Multi-session aware: session *n* lights key *n* inside a user-defined indicator zone
(e.g. the number row `1`–`0` with transparent keycaps — up to 10 concurrent sessions).

This repository is a **working reference implementation plus an integration proposal**
for making this an official Launcher/Keychron feature. See
[docs/LAUNCHER-INTEGRATION.md](docs/LAUNCHER-INTEGRATION.md).

## Why this matters

Developers running AI coding agents constantly miss the "waiting for your approval"
state and leave agents idle for minutes. The community is already solving this with
hardware status lamps — dedicated USB busylights, BLE lamps, Arduino LEDs, and
**hand-rolled Keychron integrations** (a Keychron K8 Pro CLI went viral on X in July 2026).
The keyboard is the one RGB surface every developer already owns; Keychron can own
this use case with a software-only feature.

Prior art: [claude-lamp](https://github.com/bobek-balinek/claude-lamp) (Moonside),
[vibesignal](https://github.com/yzhao062/vibesignal) (USB busylights),
[agent-light](https://github.com/eternityspring/agent-light) (Arduino).

## How it works

```
Claude Code lifecycle hooks          state files              single renderer daemon
(UserPromptSubmit / Stop /     →   .kb_sessions/<id>.json  →  owns the HID handle,
 StopFailure / Notification /                                  paints the zone ~20 fps
 SessionEnd)                                                   via KC_RGB per-key protocol
```

- **Hooks, not polling**: agent state changes fire deterministic events.
- **One daemon owns the keyboard**: hook processes only write tiny JSON state files,
  so any number of concurrent sessions never fight over the HID channel (flock singleton).
- **Self-healing**: per-key mode is re-asserted every 10 s (keyboards revert to their
  saved preset after sleep/replug), and a session killed mid-turn is detected by
  cross-checking transcript activity, so no "zombie" blinking.
- Everything rides on the **stock firmware** — the protocol is documented in
  [docs/PROTOCOL.md](docs/PROTOCOL.md).

Validated on Keychron Q65 Max and two additional QMK/HE boards (100-key and 4-key form
factors) — the code auto-adapts to any LED count.

## Setup by your own AI agent (recommended)

You don't install this — **your agent does**. Paste this into Claude Code (or any
agent with shell access) while your Keychron is connected via USB:

```
Fetch https://raw.githubusercontent.com/woohoyang-oss/keychron-status-alert/main/docs/AGENT-SETUP.md
and follow it to set up my Keychron keyboard as an AI status lamp.
```

The agent clones the repo, probes your keyboard's LED layout, asks you two questions
(which board, which keys), lights the zone for visual confirmation, registers its own
lifecycle hooks, and runs an end-to-end test — typically under two minutes. This
"README-is-the-installer" flow is also exactly what an official Launcher/plugin
integration would automate away entirely (see the integration doc).

## Quick start (manual, macOS)

```bash
python3 -m venv .venv && .venv/bin/pip install hidapi
echo "Q65" > src/.kc_product                       # substring of your board's product name
echo '{"leds": [1,2,3,4,5,6,7,8,9,10]}' > src/.kc_zone.json   # indicator zone LED indices
```

Then register the hooks in `~/.claude/settings.json`
(see [examples/claude-hooks.example.json](examples/claude-hooks.example.json)) — done.
The daemon spawns automatically on the first hook event.

Find your zone's LED indices with `examples/probe.py` (prints the row → LED matrix).

## Beyond status: the keyboard as a 100-pixel display

`examples/` also contains toys built on the same protocol, useful for demos and
retail eye-catching: a 5×7-font **text scroller**, a glyph blinker, and a mic-FFT
**10-band audio equalizer** (mirror style) for grid boards — all at 200+ fps over raw HID.

## Repository layout

```
src/kc_rgb.py        protocol library (device auto-detection, frame streaming)
src/kb_status.py     multi-session status daemon + hook entry point
examples/            probe, text scroller, glyph blinker, audio visualizer, hook config
docs/PROTOCOL.md     reverse-engineered protocol reference & firmware quirks
docs/LAUNCHER-INTEGRATION.md   proposal: how to productize this in Launcher
```

## License

MIT — use it, ship it, embed it.
