"""Multi-session Claude Code status board on a Keychron keyboard.

Each Claude session gets a vertical band; the board splits into N bands for N
live sessions (HDD-LED style):
  busy      -> blinking red
  attention -> fast-blinking orange (permission prompt / needs input)
  done      -> solid green

Hooks (stdin carries hook JSON with session_id):
  kb_status.py event busy|done|attention   (UserPromptSubmit / Stop / Notification)
  kb_status.py end                         (SessionEnd)
Renderer:
  kb_status.py _daemon    single process owning the HID device; auto-spawned
  kb_status.py off        stop daemon, clear states, restore preset effect
"""
import json
import os
import signal
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
STATE_DIR = os.path.join(BASE, ".kb_sessions")
PIDFILE = os.path.join(BASE, ".kb_status_daemon.pid")
PYTHON = os.path.join(BASE, ".venv", "bin", "python")

GRID_W, GRID_H, LED_TOTAL = 10, 10, 100
STALE_SEC = 24 * 3600
HOOK_VISIBLE_SEC = 30 * 60   # hook-registered session leaves the board after 30min idle
DISC_BUSY_SEC = 30           # transcript touched within 30s -> busy
DISC_VISIBLE_SEC = 10 * 60   # discovered session leaves the board after 10min idle
DISC_SCAN_INTERVAL = 2.0
IDLE_EXIT_SEC = 300          # daemon exits (and restores preset) after all sessions gone
PRESET_EFFECT = 3
PROJECTS_DIR = os.path.expanduser("~/.claude/projects")

RED = (0, 255, 255)
ORANGE = (21, 255, 255)
GREEN = (85, 255, 255)
OFF = (0, 0, 0)

# display scheme: normally off (no session on that key).
#   busy (working)               -> yellow blinking
#   attention (pending approval) -> orange blinking
#   done (task complete)         -> solid green until the next state change
#   error (turn failed)          -> red blinking
YELLOW = (43, 255, 255)
BLINK = 0.5


# ---------- state files ----------

def session_id_from_stdin():
    try:
        data = sys.stdin.read()
        if data.strip():
            return json.loads(data).get("session_id")
    except Exception:
        pass
    return None


def state_path(sid):
    return os.path.join(STATE_DIR, f"{sid}.json")


def read_sessions():
    sessions = []
    now = time.time()
    try:
        names = os.listdir(STATE_DIR)
    except OSError:
        return sessions
    for name in names:
        if not name.endswith(".json"):
            continue
        p = os.path.join(STATE_DIR, name)
        try:
            age = now - os.path.getmtime(p)
            if age > STALE_SEC:
                os.remove(p)
                continue
            if age > HOOK_VISIBLE_SEC:
                continue  # keep the slot reserved but hide from the board
            with open(p) as f:
                sessions.append(json.load(f))
        except (OSError, ValueError):
            continue
    sessions.sort(key=lambda s: s.get("slot", 0))
    return sessions


def discover_transcripts():
    """Find live sessions by transcript activity: {session_id: mtime}."""
    found = {}
    now = time.time()
    try:
        projects = os.scandir(PROJECTS_DIR)
    except OSError:
        return found
    for proj in projects:
        if not proj.is_dir():
            continue
        try:
            for f in os.scandir(proj.path):
                if not f.name.endswith(".jsonl"):
                    continue
                try:
                    m = f.stat().st_mtime
                except OSError:
                    continue
                if now - m <= DISC_VISIBLE_SEC:
                    found[f.name[:-6]] = m
        except OSError:
            continue
    return found


def write_state(sid, state):
    os.makedirs(STATE_DIR, exist_ok=True)
    p = state_path(sid)
    slot = None
    try:
        with open(p) as f:
            slot = json.load(f).get("slot")
    except (OSError, ValueError):
        pass
    if slot is None:
        # claim a slot unique across ALL state files (even board-hidden ones),
        # otherwise a hidden-but-alive session and a new one collide on a key
        used = set()
        try:
            for name in os.listdir(STATE_DIR):
                if name.endswith(".json"):
                    try:
                        with open(os.path.join(STATE_DIR, name)) as f:
                            used.add(json.load(f).get("slot"))
                    except (OSError, ValueError):
                        continue
        except OSError:
            pass
        slot = next(i for i in range(1000) if i not in used)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"session_id": sid, "slot": slot, "state": state,
                   "updated": time.time()}, f)
    os.replace(tmp, p)


# ---------- daemon management ----------

def daemon_pid():
    try:
        with open(PIDFILE) as f:
            pid = int(f.read().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def ensure_daemon():
    if daemon_pid():
        return
    subprocess.Popen(
        [PYTHON, os.path.abspath(__file__), "_daemon"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def stop_daemon():
    pid = daemon_pid()
    if pid:
        try:
            os.kill(pid, signal.SIGTERM)
            time.sleep(0.2)
        except OSError:
            pass
    try:
        os.remove(PIDFILE)
    except OSError:
        pass


# ---------- rendering ----------

def band_widths(n, total):
    """Split `total` LEDs into n contiguous bands (wider bands first)."""
    base, extra = divmod(total, n)
    return [base + (1 if i < extra else 0) for i in range(n)]


def load_zone():
    """Optional indicator zone: .kc_zone.json {"leds": [indices]}.
    When set, only those LEDs show status; the rest stay dark."""
    try:
        with open(os.path.join(BASE, ".kc_zone.json")) as f:
            leds = json.load(f).get("leds")
            return list(leds) if leds else None
    except (OSError, ValueError):
        return None


def build_frame(sessions, now, total, zone=None):
    """Fixed-slot renderer: session with slot k lights zone key k (1:1).
    Normally dark; only attention/error/fresh-done states show."""
    frame = [OFF] * total
    positions = [i for i in (zone or range(total)) if 0 <= i < total]
    for s in sessions:
        slot = s.get("slot", 0)
        if slot >= len(positions):
            continue
        state = s.get("state")
        blink_on = int(now / BLINK + slot) % 2 == 0   # phase offset per slot
        if state == "busy":
            color = YELLOW if blink_on else OFF
        elif state == "attention":
            color = ORANGE if blink_on else OFF
        elif state == "error":
            color = RED if blink_on else OFF
        elif state == "done":
            color = GREEN
        else:
            continue
        frame[positions[slot]] = color
    return frame


def cmd_daemon():
    # singleton: hold an exclusive flock for the daemon's lifetime.
    # Duplicate daemons (hook races, stale pidfiles) exit immediately.
    import fcntl
    lock = open(os.path.join(BASE, ".kb_status_daemon.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return

    # kill legacy painters that would fight over the LEDs
    subprocess.run(["pkill", "-f", "scroll_text.py"], capture_output=True)
    subprocess.run(["pkill", "-f", "blink_glyph.py"], capture_output=True)

    from kc_rgb import KeychronRGB, EFFECT_PER_KEY
    with open(PIDFILE, "w") as f:
        f.write(str(os.getpid()))
    kb = KeychronRGB()
    kb.set_effect(EFFECT_PER_KEY)
    total = kb.led_count() or LED_TOTAL
    zone = load_zone()
    with open(os.path.join(BASE, ".kb_status_daemon.log"), "w") as f:
        f.write(f"device={kb.product} leds={total} zone={zone}\n")
    last_frame = None
    empty_since = None
    disc_slots = {}          # session_id -> slot (for hook-less sessions)
    disc_cache = {}
    last_scan = 0.0
    last_health = 0.0
    try:
        while True:
            now = time.time()
            # the board can be replugged or reset back to its own preset;
            # re-assert per-key mode (and reopen the device) as needed
            if now - last_health >= 10:
                last_health = now
                try:
                    if kb.get_effect() != EFFECT_PER_KEY:
                        kb.set_effect(EFFECT_PER_KEY)
                        last_frame = None      # force full repaint
                except Exception:
                    try:
                        kb.close()
                    except Exception:
                        pass
                    try:
                        kb = KeychronRGB()
                        kb.set_effect(EFFECT_PER_KEY)
                        total = kb.led_count() or total
                        last_frame = None
                    except Exception:
                        time.sleep(5)
                        continue
            hook_sessions = read_sessions()
            if now - last_scan >= DISC_SCAN_INTERVAL:
                disc_cache = discover_transcripts()
                last_scan = now
            hook_ids = {s["session_id"] for s in hook_sessions}
            # reconcile hook states with real transcript activity so a killed
            # session (Stop hook never fired) can't stay "busy" forever.
            # "attention" is exempt: waiting for input writes no transcript.
            sessions = []
            for s in hook_sessions:
                sid = s["session_id"]
                m = disc_cache.get(sid)
                # only busy is cross-checked against transcript activity;
                # done/attention/error persist until SessionEnd or 30min idle
                if s.get("state") == "busy":
                    if m is None:
                        continue  # no transcript activity in 10min -> hide
                    if now - m > 120:
                        s = {**s, "state": "done"}  # killed mid-turn
                sessions.append(s)
            # discovered (hook-less) sessions render nothing in busylight
            # mode, so only hook-registered sessions are displayed
            sessions.sort(key=lambda s: s.get("slot", 0))
            # no idle-exit: the board is a dedicated indicator — with no
            # sessions it simply goes dark (all OFF frame below), and the
            # 10s health check re-asserts per-key mode after sleep/replug.
            frame = build_frame(sessions, now, total, zone)
            if frame != last_frame:
                kb.set_frame(frame, wait_ack=False)
                last_frame = frame
            time.sleep(0.05)
    finally:
        kb.close()
        try:
            os.remove(PIDFILE)
        except OSError:
            pass


# ---------- commands ----------

def cmd_event(state):
    sid = session_id_from_stdin() or os.environ.get("CLAUDE_SESSION_ID") or "unknown"
    write_state(sid, state)
    ensure_daemon()


def cmd_end():
    sid = session_id_from_stdin() or os.environ.get("CLAUDE_SESSION_ID")
    if sid:
        try:
            os.remove(state_path(sid))
        except OSError:
            pass


def cmd_off():
    stop_daemon()
    try:
        for name in os.listdir(STATE_DIR):
            os.remove(os.path.join(STATE_DIR, name))
    except OSError:
        pass
    try:
        from kc_rgb import KeychronRGB
        kb = KeychronRGB()
        kb.set_effect(PRESET_EFFECT)
        kb.close()
    except Exception:
        pass


def main():
    args = sys.argv[1:]
    try:
        if args[:1] == ["event"] and len(args) > 1:
            cmd_event(args[1])
        elif args[:1] == ["end"]:
            cmd_end()
        elif args[:1] == ["off"]:
            cmd_off()
        elif args[:1] == ["_daemon"]:
            cmd_daemon()
    except Exception:
        # hooks must never fail, but leave a trace for debugging
        try:
            import traceback
            with open(os.path.join(BASE, ".kb_status_err.log"), "a") as f:
                f.write(f"--- {time.ctime()} argv={sys.argv[1:]}\n")
                traceback.print_exc(file=f)
        except OSError:
            pass
    sys.exit(0)


if __name__ == "__main__":
    main()
