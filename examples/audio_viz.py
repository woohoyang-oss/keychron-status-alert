"""Audio spectrum visualizer on a Keychron board (10x10 grid layout assumed).

Captures the default input device (microphone picks up room music),
FFTs into 10 log-spaced bands, renders a classic EQ: green base ->
yellow -> red top, with a falling white peak-hold dot per column.

Usage: python audio_viz.py [--device N] [--gain 1.0] [--list]
Stop:  Ctrl-C / pkill -f audio_viz
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "src"))
import argparse
import subprocess
import time

import numpy as np
import sounddevice as sd

from kc_rgb import KeychronRGB, EFFECT_PER_KEY

GRID_W, GRID_H, LED_TOTAL = 10, 10, 100
SAMPLE_RATE = 44100
BLOCK = 1024                      # ~43 updates/sec
FMIN, FMAX = 60, 8000

# mirror EQ: colors by distance from center (0=center .. 4=edge)
DIST_HUE = [85, 70, 50, 25, 0]    # green -> yellow -> orange -> red
PEAK_COLOR = (0, 0, 255)          # white (s=0)
OFF = (0, 0, 0)
HALF = GRID_H // 2                # rows 4 and 5 are the center pair


def band_edges():
    return np.logspace(np.log10(FMIN), np.log10(FMAX), GRID_W + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", type=int, default=None)
    ap.add_argument("--gain", type=float, default=1.0)
    ap.add_argument("--list", action="store_true", help="list audio devices and exit")
    args = ap.parse_args()

    if args.list:
        print(sd.query_devices())
        return

    # the status-board daemon would fight over the LEDs
    subprocess.run(["pkill", "-f", "kb_status.py _daemon"], capture_output=True)
    time.sleep(0.3)

    kb = KeychronRGB()
    kb.set_effect(EFFECT_PER_KEY)

    edges = band_edges()
    freqs = np.fft.rfftfreq(BLOCK, 1 / SAMPLE_RATE)
    band_idx = [(freqs >= edges[i]) & (freqs < edges[i + 1]) for i in range(GRID_W)]
    window = np.hanning(BLOCK)

    levels = np.zeros(GRID_W)          # smoothed 0..1
    peaks = np.zeros(GRID_W)           # peak-hold rows (float)
    agc = np.full(GRID_W, 1e-6)        # per-band running max (independent auto gain)
    NOISE_FLOOR = 1e-4                 # ignore mic hiss in silence

    def render():
        frame = [OFF] * LED_TOTAL
        for c in range(GRID_W):
            h = int(round(levels[c] * HALF))      # 0..5 from center outward
            for k in range(h):
                color = (DIST_HUE[min(k, HALF - 1)], 255, 255)
                frame[(HALF - 1 - k) * GRID_W + c] = color   # upward
                frame[(HALF + k) * GRID_W + c] = color       # downward
            pk = min(int(round(peaks[c])), HALF)
            if pk > 0:
                frame[(HALF - pk) * GRID_W + c] = PEAK_COLOR
                frame[(HALF - 1 + pk) * GRID_W + c] = PEAK_COLOR
        kb.set_frame(frame, wait_ack=False)

    def callback(indata, frames, t, status):
        nonlocal agc
        mono = indata[:, 0]
        spec = np.abs(np.fft.rfft(mono * window))
        raw = np.array([spec[m].mean() if m.any() else 0.0 for m in band_idx])
        raw *= args.gain
        # per-band AGC: each column scales to its own recent max, so
        # treble columns get full range instead of hiding under the bass
        agc[:] = np.maximum(agc * 0.998, np.maximum(raw, NOISE_FLOOR))
        target = np.clip(raw / agc, 0, 1) ** 0.6  # perceptual curve
        target[raw < NOISE_FLOOR] = 0.0
        for c in range(GRID_W):
            if target[c] > levels[c]:
                levels[c] += (target[c] - levels[c]) * 0.7   # fast attack
            else:
                levels[c] += (target[c] - levels[c]) * 0.25  # slow decay
            bar = levels[c] * HALF
            peaks[c] = bar if bar > peaks[c] else max(peaks[c] - 0.15, 0)
        render()

    print("visualizer running — Ctrl-C to stop")
    try:
        with sd.InputStream(device=args.device, channels=1,
                            samplerate=SAMPLE_RATE, blocksize=BLOCK,
                            callback=callback):
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        kb.set_frame([OFF] * LED_TOTAL, wait_ack=True)
        kb.close()


if __name__ == "__main__":
    main()
