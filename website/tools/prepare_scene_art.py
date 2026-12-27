"""Shrinks a picture of a scene and names it after its chapter, so the story page finds it.

Run: python3 website/tools/prepare_scene_art.py picture.png "The River Stands Still"
Needs Pillow (pip install pillow).
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps

source, title = sys.argv[1:3]
name = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")  # the same rule as slug() in public/app.js
image = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
image.thumbnail((1200, 1200), Image.LANCZOS)
out = Path(__file__).resolve().parent.parent / "public" / "art" / "scene" / f"{name}.webp"
out.parent.mkdir(exist_ok=True)
image.save(out, quality=80, method=6)
print(out.name, image.size, out.stat().st_size // 1024, "KB")
