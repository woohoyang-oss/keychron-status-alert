"""Blink a single glyph centered on the 10x10 grid.

Usage: python blink_glyph.py K [--hue 0] [--interval 0.5] [--duration 0]
       (duration 0 = blink until killed; restores previous effect on exit)
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "src"))
import argparse
import time

from kc_rgb import KeychronRGB, EFFECT_PER_KEY
from font5x7 import FONT

GRID_W, GRID_H = 10, 10


def glyph_frame(glyph, fg, bg):
    frame = [bg] * (GRID_W * GRID_H)
    left = (GRID_W - len(glyph)) // 2
    for c, colbits in enumerate(glyph):
        for r, bit in enumerate(colbits[:7]):
            if bit == "1":
                frame[(2 + r) * GRID_W + (left + c)] = fg
    return frame


def big_glyph_frame(glyph, fg, bg):
    """Scale a 5x7 glyph to fill the whole 10x10 canvas (nearest neighbor)."""
    src_w, src_h = len(glyph), 7
    frame = [bg] * (GRID_W * GRID_H)
    for r in range(GRID_H):
        sr = min(src_h - 1, r * src_h // GRID_H)
        for c in range(GRID_W):
            sc = min(src_w - 1, c * src_w // GRID_W)
            if glyph[sc][sr] == "1":
                frame[r * GRID_W + c] = fg
    return frame


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("char")
    ap.add_argument("--hue", type=int, default=0, help="0-255 (0=red, 85=green, 170=blue)")
    ap.add_argument("--interval", type=float, default=0.5)
    ap.add_argument("--duration", type=float, default=0, help="seconds; 0 = forever")
    ap.add_argument("--big", action="store_true", help="scale glyph to fill the whole 10x10 canvas")
    args = ap.parse_args()

    glyph = FONT.get(args.char.upper()) or FONT["?"]
    fg = (args.hue % 256, 255, 255)
    off = (0, 0, 0)
    on_frame = (big_glyph_frame if args.big else glyph_frame)(glyph, fg, off)
    off_frame = [off] * (GRID_W * GRID_H)

    kb = KeychronRGB()
    prev_effect = None
    try:
        prev_effect = kb.get_effect()
        kb.set_effect(EFFECT_PER_KEY)
        time.sleep(0.2)
        deadline = time.time() + args.duration if args.duration > 0 else None
        visible = True
        while deadline is None or time.time() < deadline:
            kb.set_frame(on_frame if visible else off_frame)
            visible = not visible
            time.sleep(args.interval)
    except KeyboardInterrupt:
        pass
    finally:
        if prev_effect is not None:
            kb.set_effect(prev_effect)
        kb.close()


if __name__ == "__main__":
    main()
