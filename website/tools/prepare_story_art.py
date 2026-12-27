"""Shrinks a picture of a scene or character and names it so that the page finds it.

Run: python3 website/tools/prepare_story_art.py picture.png scene "The River Stands Still"
     python3 website/tools/prepare_story_art.py picture.png character "Odell"
Needs Pillow (pip install pillow).
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps

LONGEST = {"scene": 1200, "character": 960}  # pixels

source, kind, title = sys.argv[1:4]
if kind not in LONGEST:
    sys.exit("Say whether it is a scene or a character.")
name = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")  # the same rule as slug() in public/app.js
image = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
image.thumbnail((LONGEST[kind], LONGEST[kind]), Image.LANCZOS)
out = Path(__file__).resolve().parent.parent / "public" / "art" / kind / f"{name}.webp"
out.parent.mkdir(exist_ok=True)
image.save(out, quality=80, method=6)
print(out.name, image.size, out.stat().st_size // 1024, "KB")
