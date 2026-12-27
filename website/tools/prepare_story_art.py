"""Shrinks a picture of a scene or character and names it so that the page finds it.

Run: python3 website/tools/prepare_story_art.py picture.png scene "The River Stands Still"
     python3 website/tools/prepare_story_art.py picture.png character "Odell"

For a GIF, add the number of the frame to show people who prefer less motion (from 0), and
"still": true to its entry in world.json.
Needs Pillow (pip install pillow).
"""
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps, ImageSequence

LONGEST = {"scene": 1200, "character": 960}  # pixels

source, kind, title = sys.argv[1:4]
if kind not in LONGEST:
    sys.exit("Say whether it is a scene or a character.")
name = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")  # the same rule as slug() in public/app.js
original = Image.open(source)
moving = getattr(original, "is_animated", False)
out = Path(__file__).resolve().parent.parent / "public" / "art" / kind / f"{name}.webp"
out.parent.mkdir(exist_ok=True)
if moving:
    frames = [f.convert("RGB") for f in ImageSequence.Iterator(original)]
    still = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    frames[still].save(out.with_name(f"{name}-still.webp"), quality=80, method=6)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=original.info["duration"], loop=0, quality=80, method=6)
else:
    image = ImageOps.exif_transpose(original).convert("RGB")
    image.thumbnail((LONGEST[kind], LONGEST[kind]), Image.LANCZOS)
    image.save(out, quality=80, method=6)
print(out.name, Image.open(out).size, out.stat().st_size // 1024, "KB")
