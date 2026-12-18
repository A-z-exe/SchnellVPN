"""Generate the PNG tile assets required by an MSIX package.

Usage:
    python tools/make_msix_assets.py [source-icon.png] [output-dir]

Reads the desktop app icon (default: windows/resources/schnellvpn.png) and
writes the Microsoft Store / MSIX visual assets into windows/msix/Assets.
Run this only when the icon changes; the generated PNGs are committed.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC = ROOT / "windows" / "resources" / "schnellvpn.png"
DEFAULT_OUT = ROOT / "windows" / "msix" / "Assets"
BG = (0x17, 0x17, 0x3F, 255)  # Happ indigo, matches the app backdrop


def fit_icon(src: Image.Image, size: int, padding: int = 0) -> Image.Image:
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner = max(1, size - padding * 2)
    icon = src.copy()
    icon.thumbnail((inner, inner), Image.LANCZOS)
    canvas.alpha_composite(icon, ((size - icon.width) // 2, (size - icon.height) // 2))
    return canvas


def tile(src: Image.Image, width: int, height: int, icon_size: int) -> Image.Image:
    canvas = Image.new("RGBA", (width, height), BG)
    icon = fit_icon(src, icon_size)
    canvas.alpha_composite(icon, ((width - icon.width) // 2, (height - icon.height) // 2))
    return canvas


def main(argv: list[str]) -> int:
    src_path = Path(argv[1]) if len(argv) > 1 else DEFAULT_SRC
    out_dir = Path(argv[2]) if len(argv) > 2 else DEFAULT_OUT
    if not src_path.is_file():
        print(f"icon not found: {src_path}")
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    src = Image.open(src_path).convert("RGBA")

    # Transparent logo tiles (Windows draws them on the tile background).
    fit_icon(src, 50).save(out_dir / "StoreLogo.png")
    fit_icon(src, 44).save(out_dir / "Square44x44Logo.png")
    fit_icon(src, 24).save(out_dir / "Square44x44Logo.targetsize-24_altform-unplated.png")
    fit_icon(src, 48).save(out_dir / "Square44x44Logo.targetsize-48_altform-unplated.png")
    fit_icon(src, 150).save(out_dir / "Square150x150Logo.png")

    # Wide and large tiles carry the indigo background so the icon stays visible.
    tile(src, 310, 150, 96).save(out_dir / "Wide310x150Logo.png")
    tile(src, 310, 310, 200).save(out_dir / "Square310x310Logo.png")
    tile(src, 620, 300, 180).save(out_dir / "SplashScreen.png")

    for png in sorted(out_dir.glob("*.png")):
        print(f"wrote {png.name}: {Image.open(png).size}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
