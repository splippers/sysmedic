#!/usr/bin/env python3
"""make-splash-assets.py — render SysMedic's Plymouth boot-splash artwork.

The splash is deliberately font-free at runtime: Plymouth gets a wordmark, a glow, a spinner and solid bars as
PNGs, so it works in a minimal initramfs without waiting for fontconfig. Secure Boot is irrelevant to these files:
it verifies signed EFI binaries (shim, GRUB, kernel, modules), not theme data.

  ./make-splash-assets.py [OUTPUT_DIR]
  default: staging/shared/usr/share/plymouth/themes/sysmedic

Needs Pillow (already used by build/vm.py). The output is deterministic: same inputs, same bytes.
"""
from __future__ import annotations

import math
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO / "build/staging/shared/usr/share/plymouth/themes/sysmedic"

CYAN = (0, 191, 255)
GREEN = (0, 255, 136)
WHITE = (235, 252, 255)
DIM = (112, 158, 176)

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


@lru_cache(maxsize=None)
def font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    sys.exit("make-splash-assets: no bold sans font found (install fonts-ubuntu or fonts-dejavu-core)")


def blend(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def gradient_image(size: tuple[int, int], left: tuple[int, int, int], right: tuple[int, int, int]) -> Image.Image:
    w, h = size
    im = Image.new("RGBA", size)
    d = ImageDraw.Draw(im)
    for x in range(w):
        # One vertical line per column instead of w*h per-pixel assignments: same bytes, far fewer calls.
        d.line((x, 0, x, h - 1), fill=blend(left, right, x / max(1, w - 1)) + (255,))
    return im


def paste_masked(dst: Image.Image, fill: Image.Image, mask: Image.Image, xy: tuple[int, int] = (0, 0)) -> None:
    layer = Image.new("RGBA", dst.size, (0, 0, 0, 0))
    layer.paste(fill, xy, mask)
    dst.alpha_composite(layer)


def draw_spaced_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    fnt: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    spacing: int,
) -> int:
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += int(draw.textlength(ch, font=fnt)) + spacing
    return x - spacing


def spaced_width(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, spacing: int) -> int:
    return sum(int(draw.textlength(ch, font=fnt)) for ch in text) + spacing * (len(text) - 1)


def make_logo() -> Image.Image:
    """Transparent wordmark: SYSMEDIC, an ECG trace, and a small action line."""
    w, h = 1600, 440
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    # ── wordmark ──────────────────────────────────────────────────────────────
    f_word = font(214)
    word, tracking = "SYSMEDIC", 22
    word_w = spaced_width(d, word, f_word, tracking)
    word_x = (w - word_w) // 2
    word_y = 18
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    x = word_x
    for ch in word:
        md.text((x, word_y), ch, font=f_word, fill=255)
        x += int(md.textlength(ch, font=f_word)) + tracking

    # soft cyan glow under the letters
    glow_mask = mask.filter(ImageFilter.GaussianBlur(18))
    glow_fill = Image.new("RGBA", (w, h), CYAN + (120,))
    paste_masked(im, glow_fill, glow_mask)

    # cool-white → cyan → green gradient through the letters
    word_fill = gradient_image((w, h), WHITE, GREEN)
    paste_masked(im, word_fill, mask)

    # ── ECG trace ────────────────────────────────────────────────────────────
    line_y = 292
    pts = [
        (180, line_y), (610, line_y), (650, line_y), (672, line_y + 10),
        (692, line_y - 72), (716, line_y + 54), (738, line_y), (780, line_y),
        (1420, line_y),
    ]
    trace_mask = Image.new("L", (w, h), 0)
    td = ImageDraw.Draw(trace_mask)
    td.line(pts, fill=255, width=7, joint="curve")
    trace_fill = gradient_image((w, h), CYAN, GREEN)
    paste_masked(im, trace_fill, trace_mask)
    # leading pulse dot
    dot = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dot)
    dd.ellipse((1420 - 10, line_y - 10, 1420 + 10, line_y + 10), fill=GREEN + (255,))
    im.alpha_composite(dot.filter(ImageFilter.GaussianBlur(1)))

    # ── action line ──────────────────────────────────────────────────────────
    f_tag = font(42)
    tag, tag_tracking = "DIAGNOSE  ·  RESCUE  ·  REPORT", 11
    tag_w = spaced_width(d, tag, f_tag, tag_tracking)
    draw_spaced_text(d, ((w - tag_w) // 2, 342), tag, f_tag, DIM + (255,), tag_tracking)

    return im


def make_glow() -> Image.Image:
    """Transparent elliptical glow behind the wordmark."""
    size = 512
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = im.load()
    cx = cy = (size - 1) / 2
    for y in range(size):
        for x in range(size):
            d = math.hypot((x - cx) / (size * 0.5), (y - cy) / (size * 0.34))
            if d >= 1:
                continue
            a = int((1 - d) ** 2 * 150)
            px[x, y] = CYAN + (a,)
    return im


def make_spinner() -> Image.Image:
    """A 128 px partial ring with a cyan→green gradient; Plymouth rotates it."""
    size, pad = 128, 12
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    box = (pad, pad, size - pad, size - pad)
    steps = 72
    for i in range(steps):
        t0 = i / steps
        colour = blend(CYAN, GREEN, t0)
        start = -90 + t0 * 300
        d.arc(box, start=start, end=start + 300 / steps + 2, fill=colour + (255,), width=8)
    # bright leading tip
    angle = math.radians(-90 + 300)
    r = (size - 2 * pad) / 2
    cx = cy = size / 2
    tip = (cx + r * math.cos(angle), cy + r * math.sin(angle))
    d.ellipse((tip[0] - 6, tip[1] - 6, tip[0] + 6, tip[1] + 6), fill=GREEN + (255,))
    return im


def make_bars() -> tuple[Image.Image, Image.Image]:
    track = Image.new("RGBA", (1, 8), (18, 48, 58, 255))
    fill = Image.new("RGBA", (1, 8), CYAN + (255,))
    return track, fill


def make_dot() -> Image.Image:
    size = 64
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = im.load()
    c = (size - 1) / 2
    for y in range(size):
        for x in range(size):
            d = math.hypot(x - c, y - c) / (size / 2)
            if d < 1:
                a = int((1 - d) ** 1.6 * 255)
                px[x, y] = blend(GREEN, CYAN, d * 0.6) + (a,)
    return im


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    out.mkdir(parents=True, exist_ok=True)
    assets = {
        "logo.png": make_logo(),
        "glow.png": make_glow(),
        "spinner.png": make_spinner(),
        "dot.png": make_dot(),
    }
    track, fill = make_bars()
    assets["bar-bg.png"] = track
    assets["bar-fill.png"] = fill
    for name, image in assets.items():
        # optimize=True keeps the initramfs small; no timestamps are written, so the output is reproducible
        image.save(out / name, "PNG", optimize=True)
        print(f"{out / name}: {image.size[0]}x{image.size[1]}")


if __name__ == "__main__":
    main()
