# Proposal: "AI Agent Status Lamp" as an official Keychron feature

## The demand

Developers who run AI coding agents (Claude Code, Codex CLI, Gemini CLI) lose minutes
every time an agent silently waits for approval. The community already builds hardware
status lamps — and increasingly on Keychron keyboards specifically (a K8 Pro
integration went viral on X in July 2026). Every element of this feature already exists
in shipping Keychron firmware; what is missing is an official, one-toggle experience.

Gaming vendors proved the category (SteelSeries GameSense, Razer Chroma "keyboard as a
notification surface"), but nobody has claimed it **for the AI-developer workflow**.
Keychron's open-firmware + driverless-Launcher story fits it better than anyone.

## Key architectural fact

Agent lifecycle states (working / pending-approval / done / error) are emitted only as
**local hook events** on the developer's machine:

- A web page (Launcher) cannot receive them by itself, and a WebHID tab would need to
  stay open and hold the interface forever.
- **MCP alone cannot do this either.** MCP tools run when the *model chooses* to call
  them; "pending approval" happens exactly when the model is *not* running. Lifecycle
  signaling must come from hooks; MCP is valuable as an *interactive* control surface
  ("make my keyboard a pomodoro timer") and for clients without shell access.

Therefore some minimal local component is unavoidable. The proposal is to make it as
small and invisible as possible, and let Launcher be the configuration UI.

## Proposed architecture (three tiers, incremental)

### Tier 1 — `keychron-cli` + Launcher config page  *(software-only, weeks)*

- A tiny cross-platform open-source CLI/daemon:
  `keychron status busy|attention|done|error` (this repo is a working prototype:
  hook → state file → single flock'd renderer daemon).
- Launcher gains an **"Agent Status Lamp"** page: a toggle plus per-state color/pattern
  and zone selection (whole board / a row / specific keys), saved to the keyboard
  profile. Launcher generates the agent-side hook config (copy-paste or one-click
  install) pointing at the CLI.
- Works today on stock firmware via the protocol in [PROTOCOL.md](PROTOCOL.md).
- Position it agent-agnostic: Claude Code, Codex CLI and Gemini CLI all expose
  equivalent hook/notify mechanisms.

### Tier 2 — official Claude Code **plugin**  *(the real "toggle switch" UX)*

Claude Code plugins bundle hooks + skills + MCP servers in one install. An official
`keychron` plugin would make setup literally one command:

```
keychron plugin
 ├─ hooks  → automatic status lamp (busy / pending / done / error)
 ├─ skill  → setup wizard + lighting-control knowledge (zone picker, colors)
 └─ mcp    → typed lighting tools for clients without shell access
```

### Tier 3 — Keychron MCP server  *(differentiator)*

Same binary, `--mcp` mode: `keyboard_set_key_color`, `keyboard_play_effect`,
`keyboard_notify`. Enables agent-driven lighting ("flash green when the deploy
finishes") across every MCP client (Claude Desktop, Cursor, …). Notably, the Launcher
web bundle already contains AI tooling for lighting (`set_key_light_color`), so this
is an extension of existing internal work, not a new direction.

## Embedding in Launcher — concrete design

This section answers the practical question: *what exactly does Launcher ship, and how
do a browser tab and a local event source cooperate without Keychron becoming a
driver company?*

### 1. UI placement

A new **"Status Lamp"** page in the Launcher sidebar (next to Keymap / Lighting /
Macro), containing:

- **Master toggle** — on/off for the feature.
- **Zone picker** — the user clicks keys on the already-rendered keyboard layout to
  select indicator keys (reuses the existing per-key RGB selection UI as-is).
  Presets: "number row", "F-row", "right column", "whole board".
- **Per-state style** — color + pattern (solid / blink / fast-blink) for
  *working / pending-approval / done / error*, with a **live preview** button
  (Launcher already holds the WebHID handle, so previewing is one SetLedColor away).
- **Agent selector** — Claude Code / Codex CLI / Gemini CLI checkboxes, which decide
  what hook/notify config gets generated in step 4.

### 2. Configuration storage: the keyboard itself

The zone and per-state styles are written to the **keyboard's onboard memory**
(a new KC_RGB subcommand or a reserved VIA custom-channel block — tens of bytes).

This is the key design decision, because it neatly decouples the two halves:

```
Launcher (browser, WebHID)  ──writes config──▶  keyboard EEPROM
local daemon (hidapi)       ──reads  config──▶  renders states accordingly
```

- No Launcher↔daemon IPC, no localhost server, no CORS, no pairing UX.
- The keyboard carries its own indicator config across machines — plug it into a
  second computer running the daemon and it behaves identically.
- Launcher stays what it is today: a configurator that talks to the keyboard.

### 3. The local signal bridge: one tiny daemon

Agent lifecycle events exist only as local processes, so a browser tab cannot be the
runtime. The runtime is a **single static binary** (`keychron-agentd`, Go/Rust, no
dependencies, ~1 MB):

- Receives state changes as one-shot CLI calls from agent hooks
  (`keychron-agentd status busy --session <id>`), maintains per-session slots,
  renders onto the configured zone. (This repo's Python daemon is the working
  blueprint: state files + a flock'd single renderer + 10 s re-assertion of per-key
  mode to survive sleep/replug.)
- **Distribution from Launcher**: when the master toggle is switched on, Launcher
  offers the signed download / `brew install keychron-agentd` / `winget install`
  one-liner.
- **Liveness indication without a local server**: the daemon periodically writes a
  heartbeat value to a scratch byte on the keyboard; Launcher reads it over WebHID
  and shows "agent daemon: active". The keyboard doubles as the IPC bus — again, no
  localhost networking.

### 4. Hook config generation

Launcher renders ready-to-paste snippets per selected agent (Claude Code
`settings.json` hooks, Codex/Gemini equivalents) with the daemon path filled in —
or, one step better, the daemon self-installs them: `keychron-agentd install --claude`
(idempotent, versioned, uninstallable). The Launcher page simply shows that command.

### 5. Shared-channel etiquette

Launcher tab and daemon share the 0xFF60 raw HID interface. Both must filter
responses by command echo (both already effectively do). Long-term, the firmware
overlay command in the wishlist below reduces daemon traffic to state transitions
only, making contention negligible.

### 6. Rollout phases

| Phase | Ships | Effort |
|---|---|---|
| A | Docs + link community CLIs from a Launcher help page | days |
| B | Official `keychron-agentd` + Status Lamp page (config in keyboard EEPROM) | weeks |
| C | Firmware indicator-overlay + Claude Code plugin + MCP mode | 1–2 quarters |

Phase B is the sweet spot: software-only, works on every shipping Launcher-compatible
board, and the toggle-switch UX the community is asking for.

## Firmware wishlist (optional, unlocks a premium experience)

None of these block Tier 1, but each removes a host-side workaround:

1. **Indicator overlay mode** — render N designated keys from a host-supplied buffer
   *on top of* the user's normal lighting effect, surviving sleep/replug. This is the
   single highest-value change: today per-key mode hijacks the whole board and reverts
   after sleep (hosts must re-assert every few seconds).
2. **Honor V (brightness) in per-key colors** — currently only H/S render.
3. A documented status endpoint (e.g. `KC_RGB SetIndicator zone state`) so future
   firmware can animate states natively and hosts send one byte instead of frames.

## Multi-session support (differentiating detail)

Power users run 5–10 agent sessions concurrently. The reference implementation maps
session *n* to zone key *n* (transparent keycaps on the number row work beautifully),
with per-key blink phase offsets so adjacent same-color keys stay distinguishable.
This is a feature no busylight can copy — a single light cannot show ten sessions.

## What this repo provides HQ

- Working end-to-end prototype (hooks → daemon → keyboard) in ~400 lines of Python
- Verified protocol documentation incl. quirks measured on three boards
- A demo suite (text scroller, audio visualizer) for marketing/retail content

We are happy to support integration, testing across the lineup, and a co-announced
launch. Contact: TOBE Networks (Keychron Korea distributor).
