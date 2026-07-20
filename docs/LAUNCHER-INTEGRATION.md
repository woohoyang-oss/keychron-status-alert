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
