"""Cleans a transparent picture for the map: removes faint specks, trims, shrinks.

Run: python3 website/tools/prepare_map_art.py picture.png st-johns
Needs Pillow (pip install pillow).
"""
import sys
from pathlib import Path

from PIL import Image

source, name = sys.argv[1:3]
image = Image.open(source).convert("RGBA")
alpha = image.getchannel("A")
if alpha.getextrema()[0] > 0:
    sys.exit("This picture has no transparent background. Ask for a transparent PNG.")
alpha = alpha.point(lambda v: 0 if v < 40 else 255 if v > 215 else round((v - 40) * 255 / 175))
image.putalpha(alpha)
image = image.crop(alpha.getbbox())
image.thumbnail((700, 700), Image.LANCZOS)
out = Path(__file__).resolve().parent.parent / "public" / "art" / "map" / f"{name}.webp"
image.save(out, quality=80, method=6)
print(out.name, image.size, out.stat().st_size // 1024, "KB")
