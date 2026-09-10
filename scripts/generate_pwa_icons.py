# ==============================================================
# GENERATE PWA ICONS — draws placeholder home-screen icon PNGs
# ==============================================================

"""One-off: generate placeholder PWA home-screen icons.

Draws a simple monogram in the app's own colour scheme (--bg / --accent from
styles.css) since there's no designer artwork yet. Swap
src/frontend/static/icons/icon-*.png with real artwork later - no manifest
changes needed as long as the filenames/sizes stay the same.

Usage:
    python -m scripts.generate_pwa_icons
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BG_COLOR = "#0a0a0d"
ACCENT_COLOR = "#ff3b30"
MONOGRAM = "D"

# No Orbitron TTF is bundled in the repo - fall back through a few common
# Windows bold system fonts, then Pillow's built-in bitmap font.
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\seguisb.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
]

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "src" / "frontend" / "static" / "icons"
SIZES = (192, 512)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def _draw_icon(size: int) -> Image.Image:
    image = Image.new("RGB", (size, size), BG_COLOR)
    draw = ImageDraw.Draw(image)

    font = _load_font(int(size * 0.6))
    bbox = draw.textbbox((0, 0), MONOGRAM, font=font)
    text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    position = ((size - text_w) / 2 - bbox[0], (size - text_h) / 2 - bbox[1])

    draw.text(position, MONOGRAM, fill=ACCENT_COLOR, font=font)
    return image


def run() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for size in SIZES:
        path = OUTPUT_DIR / f"icon-{size}.png"
        _draw_icon(size).save(path)
        print(f"Wrote {path}")


if __name__ == "__main__":
    run()
