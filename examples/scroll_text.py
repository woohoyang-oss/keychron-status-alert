"""Scroll text across a Keychron board's LED grid (10x10 layout assumed).

Usage: python scroll_text.py "TOBE" [--fps 10] [--hue 0] [--loops 1]
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "src"))
import argparse
import time

from kc_rgb import KeychronRGB, EFFECT_PER_KEY
from font5x7 import render_text

GRID_W, GRID_H = 10, 10
TEXT_TOP_ROW = 2  # 7-row glyphs vertically centered: rows 2-8


def led_index(row, col):
    return row * GRID_W + col


def frame_from_window(window_cols, fg_hsv, bg_hsv):
    """window_cols: GRID_W columns of 7 bools -> 100-entry HSV frame."""
    frame = [bg_hsv] * (GRID_W * GRID_H)
    for c, colbits in enumerate(window_cols):
        for r, on in enumerate(colbits):
            if on:
                frame[led_index(TEXT_TOP_ROW + r, c)] = fg_hsv
    return frame


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text")
    ap.add_argument("--fps", type=float, default=10.0)
    ap.add_argument("--hue", type=int, default=0, help="0-255 (0=red, 85=green, 170=blue)")
    ap.add_argument("--loops", type=int, default=1, help="0 = loop forever")
    ap.add_argument("--keep", action="store_true", help="stay in per-key mode after scrolling")
    ap.add_argument("--fg", type=str, default=None, help="text color as H,S,V (each 0-255); overrides --hue")
    ap.add_argument("--bg", type=str, default="0,0,0", help="background color as H,S,V (each 0-255)")
    ap.add_argument("--bg-duty", type=float, default=1.0,
                    help="0<duty<=1: fraction of time bg keys are lit. Firmware ignores per-key "
                         "V, so dim colors are simulated by fast checkerboard-phase dithering.")
    args = ap.parse_args()

    def parse_hsv(s):
        h, sa, v = (int(x) % 256 for x in s.split(","))
        return (h, sa, v)

    fg = parse_hsv(args.fg) if args.fg else (args.hue % 256, 255, 255)
    bg = parse_hsv(args.bg)

    cols = render_text(args.text)
    # lead-in/out so text enters from the right and fully exits left
    empty = [[False] * 7]
    strip = empty * GRID_W + cols + empty * GRID_W

    kb = KeychronRGB()
    try:
        prev_effect = kb.get_effect()
        kb.set_effect(EFFECT_PER_KEY)
        time.sleep(0.2)

        delay = 1.0 / args.fps
        loop = 0
        if args.bg_duty >= 1.0:
            while args.loops == 0 or loop < args.loops:
                for offset in range(len(strip) - GRID_W + 1):
                    window = strip[offset:offset + GRID_W]
                    kb.set_frame(frame_from_window(window, fg, bg))
                    time.sleep(delay)
                loop += 1
        else:
            # dithered mode: stream subframes at max rate; bg keys lit only on
            # their phase tick so their average brightness ~= bg_duty
            period = max(2, round(1.0 / args.bg_duty))
            off = (0, 0, 0)
            n_offsets = len(strip) - GRID_W + 1
            offset, tick = 0, 0
            next_shift = time.time() + delay
            while args.loops == 0 or loop < args.loops:
                window = strip[offset:offset + GRID_W]
                text_mask = [False] * (GRID_W * GRID_H)
                for c, colbits in enumerate(window):
                    for r, on in enumerate(colbits):
                        if on:
                            text_mask[(TEXT_TOP_ROW + r) * GRID_W + c] = True
                # hold this scroll offset until next_shift, streaming dither ticks
                while time.time() < next_shift:
                    frame = [
                        fg if text_mask[i] else
                        (bg if (i // GRID_W + i % GRID_W + tick) % period == 0 else off)
                        for i in range(GRID_W * GRID_H)
                    ]
                    kb.set_frame(frame, wait_ack=False)
                    tick += 1
                next_shift += delay
                offset += 1
                if offset >= n_offsets:
                    offset = 0
                    loop += 1

        if not args.keep and prev_effect is not None:
            kb.set_effect(prev_effect)  # not saved -> reboot state untouched
    except KeyboardInterrupt:
        pass
    finally:
        kb.close()


if __name__ == "__main__":
    main()
