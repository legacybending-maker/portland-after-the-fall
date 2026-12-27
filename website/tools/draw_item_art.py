"""Draws the pixel art for things in the characters' packs, and lists it for the page.

Run: python3 website/tools/draw_item_art.py             (writes public/art/item and public/data/items.json)
     python3 website/tools/draw_item_art.py sheet.png   (also makes one big picture of everything, to look over)

To add a thing, write a function below with its exact name from the pack in @item. The names that
start with "Any" are for things found in play that have no picture of their own: WORDS says which
word in a name leads to which of them.

To use a painting instead, run: python3 website/tools/draw_item_art.py --painted picture.png "The Understudy"
Needs Pillow (pip install pillow).
"""
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

SIZE = 32
PUBLIC = Path(__file__).resolve().parent.parent / "public"
ART, LIST = PUBLIC / "art" / "item", PUBLIC / "data" / "items.json"

# Each material from its lightest to its darkest.
BRASS = "#ffe9a0 #e0ac45 #a8702a #5e3a17".split()
COPPER = "#ffd0a0 #d98a55 #a35733 #5a2b1b".split()
IRON = "#dfe6e8 #9daab0 #66747c #333e46".split()
BLACK = "#7b8288 #474d54 #2f343a #181b20".split()
STONE = "#d8d5c8 #a7a496 #76746a #434239".split()
LEATHER = "#d9a066 #a86b3c #764425 #402213".split()
WOOD = "#e8b878 #bd8248 #875429 #4a2a14".split()
PAPER = "#fffdf0 #f0e2bd #cfb585 #7d6140".split()
WHITE = "#ffffff #ece8e0 #bdb8b4 #6a6670".split()
CREAM = "#fff6dc #ead9b0 #c0a578 #75603f".split()
GREEN = "#b5dc7c #6fa84a #41763a #1f4427".split()
MOSS = "#a9b678 #728249 #4c5a33 #29331f".split()
TEAL = "#a6e6d8 #4faea4 #2c7774 #153f46".split()
BLUE = "#a9cdea #5c8fc4 #3a6194 #1e3557".split()
WATER = "#e2f8ff #8fd4ee #4a9fcb #235f8c".split()
PURPLE = "#cfa3ec #8d5bb8 #5f3a88 #331d50".split()
LAVENDER = "#e3ccff #ab8be0 #7a5cb4 #432f70".split()
RED = "#f5a183 #cc4b3a #8f2b2c #4c1520".split()
RUST = "#f2b37a #c96f36 #8f4522 #4a2114".split()
ROSE = "#ffc6cf #e07a92 #a84866 #5a2038".split()
GOLD = "#fff7b8 #ffd24a #dd9426 #7e4714".split()
GLASS = "#f4fffb #c5e4de #8fb9b6 #4a6d70".split()

INK = "#241a1e"
PICTURES = {}


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")  # the same rule as slug() in public/app.js


def item(title):
    def add(draw):
        PICTURES[slug(title)] = draw
        return draw
    return add


# Shapes. Corners are included, and (0, 0) is the top left.
def box(*corners):
    return lambda d: d.rectangle(corners, fill=1)


def oval(*corners):
    return lambda d: d.ellipse(corners, fill=1)


def poly(*points):
    return lambda d: d.polygon(points, fill=1)


def line(*points, w=2):
    return lambda d: d.line(points, fill=1, width=w)


def arc(x0, y0, x1, y1, start, end, w=2):
    return lambda d: d.arc((x0, y0, x1, y1), start, end, fill=1, width=w)


def pixels(*shapes):
    mask = Image.new("1", (SIZE, SIZE))
    for shape in shapes:
        shape(ImageDraw.Draw(mask))
    return {(i % SIZE, i // SIZE) for i, on in enumerate(mask.get_flattened_data()) if on}


def rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


class Sprite:
    def __init__(self):
        self.at = {}

    def part(self, colours, *shapes, cut=(), edge=True):
        """A solid piece, lit from the upper left and set off from whatever is behind it."""
        light, middle, shade, deep = map(rgb, colours)
        body = pixels(*shapes) - pixels(*cut)
        if edge:
            for x, y in body:
                for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if near not in body and near in self.at:
                        self.at[near] = deep
        for x, y in body:
            lit, dim = (x - 1, y - 1) not in body, (x + 1, y + 1) not in body
            soft = (x + 2, y + 2) not in body and (x - 2, y - 2) in body
            self.at[x, y] = middle if lit and dim else light if lit else shade if dim or soft else middle
        return self

    def flat(self, colour, *shapes):
        self.at.update(dict.fromkeys(pixels(*shapes), rgb(colour)))
        return self

    def dots(self, colour, *points):
        self.at.update(dict.fromkeys(points, rgb(colour)))
        return self

    def glow(self, colour, *points):
        """Dots that float free, with no outline round them."""
        self.free = getattr(self, "free", {}) | dict.fromkeys(points, rgb(colour))
        return self

    def image(self):
        out = Image.new("RGBA", (SIZE, SIZE))
        for (x, y), colour in self.at.items():
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if near not in self.at and 0 <= near[0] < SIZE and 0 <= near[1] < SIZE:
                    out.putpixel(near, (*rgb(INK), 255))
        for spot, colour in (self.at | {k: v for k, v in getattr(self, "free", {}).items() if k not in self.at}).items():
            if 0 <= spot[0] < SIZE and 0 <= spot[1] < SIZE:
                out.putpixel(spot, (*colour, 255))
        return out


def gear(s, x, y, colours, r=5):
    rim, wide, hole = round(r * .7), round(r * .2), round(r * .25)
    far = [box(x + dx * rim - wide, y + dy * rim - wide, x + dx * rim + wide, y + dy * rim + wide) for dx in (-.85, .85) for dy in (-.85, .85)]
    s.part(colours, oval(x - rim, y - rim, x + rim, y + rim), box(x - wide, y - r, x + wide, y + r), box(x - r, y - wide, x + r, y + wide), *far)
    s.flat(INK, oval(x - hole, y - hole, x + hole, y + hole))


def jar(s, x0, y0, x1, y1, inside, lid, level=3):
    s.part(GLASS, box(x0 + 1, y0, x1 - 1, y1), box(x0, y0 + 2, x1, y1 - 1))
    s.part(inside, box(x0 + 1, y0 + level, x1 - 1, y1 - 1), edge=False)
    s.dots("#ffffff", *[(x0 + 2, y) for y in range(y0 + 3, y0 + 8)])
    s.part(lid, box(x0 + 1, y0 - 3, x1 - 1, y0 - 1))


def flame(s, x, y):
    s.flat("#ff9d2e", oval(x - 2, y - 3, x + 2, y + 3)).flat("#fff3a8", oval(x - 1, y - 1, x + 1, y + 2)).dots("#ff9d2e", (x, y - 4))


# ---- Jeff ----

@item("The Contrary Compass")
def _(s):
    s.part(BRASS, oval(11, 1, 20, 9), cut=[oval(14, 3, 17, 7)])
    s.part(BRASS, oval(3, 6, 28, 30)).part(PAPER, oval(7, 10, 24, 26))
    s.dots("#7d6140", (15, 11), (16, 11), (15, 25), (16, 25), (8, 18), (23, 18), (10, 13), (21, 13), (10, 23), (21, 23))
    s.part(RED, poly((14, 17), (17, 20), (22, 12))).part(BLUE, poly((14, 17), (17, 20), (10, 24)))
    s.dots("#ffe9a0", (15, 18), (16, 18)).glow("#ffd24a", (28, 5), (28, 4), (28, 6), (27, 5), (29, 5), (3, 5))


@item("Crank lantern")
def _(s):
    s.part(IRON, arc(9, 1, 21, 15, 180, 360))
    s.flat("#ffd24a", box(10, 12, 20, 24)).flat("#fff3a8", box(12, 14, 18, 23))
    flame(s, 15, 19)
    s.part(BRASS, poly((8, 11), (22, 11), (18, 7), (12, 7))).part(BRASS, box(8, 25, 22, 29))
    s.part(BRASS, box(9, 12, 10, 24), edge=False).part(BRASS, box(20, 12, 21, 24), edge=False)
    s.part(IRON, line((23, 27), (27, 27), (27, 20))).part(WOOD, box(25, 17, 29, 20))


@item("Leather tool roll")
def _(s):
    s.part(IRON, box(6, 8, 8, 18), oval(4, 2, 10, 9), cut=[box(6, 1, 8, 5)])
    s.part(RED, box(13, 2, 17, 10)).part(IRON, box(14, 11, 16, 18))
    s.part(WOOD, box(22, 2, 25, 8)).part(IRON, poly((21, 9), (26, 9), (25, 18), (22, 18)))
    s.part(LEATHER, box(2, 14, 29, 29)).part(LEATHER, box(2, 18, 29, 29))
    s.dots("#402213", *[(x, y) for x in (11, 20) for y in range(19, 29)])
    s.dots("#e8c08a", *[(x, 19) for x in range(4, 29, 2)], *[(x, 27) for x in range(4, 29, 2)])


@item("Waxed rain cloak")
def _(s):
    s.part(MOSS, poly((11, 9), (20, 9), (28, 28), (23, 30), (8, 30), (3, 28)))
    s.part(MOSS, oval(8, 1, 23, 16)).flat("#1b2117", oval(11, 5, 20, 15))
    s.dots("#29331f", *[(15, y) for y in range(19, 30)], *[(10, y) for y in range(20, 29)], *[(21, y) for y in range(20, 29)])
    s.part(BRASS, box(14, 15, 17, 18))
    s.glow("#8fd4ee", (3, 6), (3, 7), (28, 9), (28, 10), (5, 15), (5, 16), (27, 2), (27, 3))


@item("Field notebook and old TriMet map")
def _(s):
    s.part(PAPER, poly((12, 3), (18, 6), (24, 3), (30, 6), (30, 23), (24, 20), (18, 23), (12, 20)))
    s.dots("#cfb585", *[(18, y) for y in range(7, 23)], *[(24, y) for y in range(4, 20)])
    s.flat("#cc4b3a", line((13, 8), (20, 12), (29, 10), w=1)).flat("#3a6194", line((26, 5), (22, 13), (27, 20), w=1))
    s.flat("#41763a", line((15, 6), (20, 9), w=1))
    s.part(LEATHER, box(2, 11, 16, 29)).part(CREAM, box(5, 14, 13, 18)).dots("#75603f", *[(x, 16) for x in range(7, 12)])
    s.part(RED, box(12, 24, 13, 30), edge=False)


@item("Pocketknife and fire steel")
def _(s):
    s.part(IRON, poly((14, 13), (18, 17), (29, 6), (29, 2), (25, 3)))
    s.part(RED, line((5, 24), (15, 15), w=6)).dots("#ffe9a0", (6, 23), (14, 15), (10, 19))
    s.part(BLACK, line((14, 28), (26, 22), w=3)).part(WOOD, line((24, 23), (29, 20), w=5))
    s.glow("#ffd24a", (12, 25), (10, 28), (9, 30), (12, 30)).glow("#ff9d2e", (11, 26), (11, 29), (13, 24))


@item("Tin of salvaged screws")
def _(s):
    for x, y in ((9, 5), (15, 3), (20, 6)):
        s.part(IRON, box(x - 2, y, x + 2, y + 1), box(x, y + 1, x + 1, y + 11))
        s.dots("#333e46", (x, y + 4), (x + 1, y + 6), (x, y + 8))
    s.part(IRON, oval(3, 9, 26, 16)).flat("#333e46", oval(5, 11, 24, 15))
    for x in (8, 13, 19):
        s.part(BRASS, box(x, 9, x + 1, 14))
    s.part(TEAL, box(3, 14, 26, 26), oval(3, 22, 26, 29), cut=[oval(5, 9, 24, 15)])
    gear(s, 23, 24, BRASS, 6)


@item("Ticking lantern")
def _(s):
    s.part(BRASS, arc(9, 0, 22, 14, 180, 360))
    s.part(BRASS, poly((7, 11), (24, 11), (19, 6), (12, 6))).part(BRASS, box(6, 25, 25, 29)).part(BRASS, box(8, 12, 23, 24))
    s.flat("#ffd24a", oval(9, 11, 22, 25)).flat("#fff3a8", oval(10, 12, 21, 24))
    s.dots("#5e3a17", (15, 13), (16, 13), (15, 23), (16, 23), (11, 18), (20, 18))
    s.flat(INK, line((15, 18), (15, 14), w=1), line((15, 18), (18, 20), w=1))
    s.glow("#ffd24a", (4, 14), (3, 18), (4, 22), (27, 14), (28, 18), (27, 22))


@item("Blank damp map")
def _(s):
    s.part(PAPER, poly((4, 6), (27, 3), (28, 25), (5, 27))).part(PAPER, oval(2, 4, 8, 9), box(4, 5, 27, 8)).part(PAPER, box(4, 24, 27, 27), oval(23, 22, 29, 28))
    s.flat("#d3cba9", oval(17, 11, 26, 20), oval(7, 17, 13, 22)).flat("#b9c4b4", oval(19, 13, 25, 19))
    s.part(WATER, poly((9, 27), (7, 30), (11, 30))).part(WATER, poly((21, 27), (19, 30), (23, 30)))
    s.glow("#8fd4ee", (30, 13), (30, 14), (2, 18), (2, 19))


# ---- Maegen ----

@item("The Homecoming Kettle")
def _(s):
    s.part(BLACK, arc(7, 5, 23, 21, 185, 355, 3))
    s.part(COPPER, poly((20, 20), (26, 12), (30, 12), (24, 26))).part(COPPER, oval(4, 13, 25, 30), cut=[box(0, 29, 31, 31)])
    s.part(COPPER, box(10, 12, 19, 14)).part(BLACK, box(13, 9, 16, 11))
    s.dots("#ffe9d0", (8, 18), (7, 19), (7, 20), (7, 21))
    s.glow("#f5a7b8", (26, 3), (28, 3), (25, 4), (26, 4), (27, 4), (28, 4), (29, 4), (26, 5), (27, 5), (28, 5), (27, 6)).glow("#ffffff", (28, 9), (27, 8))


@item("Tool apron")
def _(s):
    s.part(LEATHER, arc(10, 0, 21, 12, 180, 360))
    s.part(LEATHER, line((1, 15), (8, 17)), line((23, 17), (30, 15)))
    s.part(BLUE, poly((10, 6), (21, 6), (22, 14), (26, 16), (26, 30), (5, 30), (5, 16), (9, 14)))
    s.part(IRON, box(8, 16, 9, 21)).part(RED, box(12, 15, 13, 21)).part(WOOD, box(19, 16, 21, 21))
    s.part(BLUE, box(7, 20, 14, 27)).part(BLUE, box(17, 20, 24, 27)).part(BLUE, box(12, 8, 19, 12))
    s.dots("#ffe9a0", (7, 20), (14, 20), (17, 20), (24, 20), (12, 8), (19, 8))


@item("Sewing and gear repair kit")
def _(s):
    s.part(RED, box(4, 6, 14, 18)).part(WOOD, box(2, 3, 16, 5)).part(WOOD, box(2, 19, 16, 21))
    s.dots("#8f2b2c", *[(x, y) for y in (8, 11, 14, 17) for x in range(5, 14)])
    s.part(IRON, line((18, 24), (28, 4))).dots(INK, (27, 6), (26, 7))
    s.glow("#cc4b3a", (15, 14), (16, 13), (18, 12), (19, 12), (21, 11), (23, 10), (24, 9), (25, 8))
    s.part(GREEN, box(16, 21, 26, 30)).dots("#fff6dc", *[(x, y) for x in range(17, 26, 2) for y in (22, 29)], *[(x, y) for x in (17, 25) for y in range(22, 30, 2)])
    s.part(BRASS, oval(5, 22, 13, 30)).dots("#5e3a17", (8, 25), (10, 25), (8, 27), (10, 27))


@item("Sourdough starter in a jar")
def _(s):
    jar(s, 6, 10, 25, 30, CREAM, CREAM, 6)
    s.dots("#c0a578", (10, 19), (11, 19), (16, 22), (17, 22), (16, 23), (21, 18), (12, 26), (20, 27), (21, 27), (15, 17))
    s.dots("#fff6dc", (10, 18), (16, 21), (21, 17), (20, 26))
    s.part(BLUE, poly((5, 12), (8, 5), (12, 2), (19, 2), (23, 5), (26, 12), (22, 10), (18, 12), (13, 10), (9, 12)))
    s.dots("#ffffff", (12, 5), (16, 4), (20, 6), (10, 9), (15, 8), (22, 9)).part(WOOD, box(7, 7, 24, 8), edge=False)


@item("Hand-crank label maker")
def _(s):
    s.part(TEAL, poly((3, 17), (17, 9), (27, 18), (27, 24), (3, 27))).part(TEAL, oval(9, 4, 24, 19)).part(WHITE, oval(13, 8, 20, 15))
    s.dots(INK, (16, 5), (22, 11), (11, 11), (16, 18), (20, 7), (12, 7), (20, 16), (12, 16))
    s.part(IRON, line((16, 11), (25, 5))).part(RED, oval(23, 2, 28, 7))
    s.part(WHITE, poly((3, 21), (1, 23), (1, 30), (15, 30), (15, 26), (5, 26)))
    s.dots(INK, (4, 28), (6, 28), (7, 28), (9, 28), (11, 28), (12, 28))


@item("Canning jars and beeswax wraps")
def _(s):
    jar(s, 16, 7, 28, 24, GREEN, BRASS)
    jar(s, 3, 9, 15, 27, RED, BRASS)
    s.dots("#f5a183", (7, 17), (11, 20), (8, 23), (12, 15))
    s.part(GOLD, poly((13, 22), (28, 19), (30, 27), (15, 30))).dots("#dd9426", (17, 24), (19, 26), (21, 23), (23, 25), (25, 22), (27, 24), (18, 28), (25, 27))


@item("Lavender bundle")
def _(s):
    for x, top in ((5, 5), (25, 4), (10, 2), (20, 2), (15, 1)):
        s.flat("#41763a", line((x + 1, top + 10), (15, 21), w=1))
        s.part(LAVENDER, oval(x - 1, top, x + 3, top + 12)).dots("#7a5cb4", (x, top + 3), (x + 2, top + 5), (x, top + 7), (x + 2, top + 9))
    s.part(GREEN, poly((13, 18), (18, 18), (22, 30), (18, 28), (15, 30), (12, 28), (9, 30)))
    s.part(CREAM, box(12, 19, 19, 22)).part(CREAM, line((19, 21), (24, 25)))


@item("Half a roll of duct tape")
def _(s):
    s.part(IRON, box(17, 24, 29, 29)).dots("#dfe6e8", (28, 25), (29, 27))
    s.part(IRON, oval(2, 3, 26, 29)).part(WOOD, oval(7, 9, 21, 23), cut=[oval(9, 11, 19, 21)])
    for spot in pixels(oval(9, 11, 19, 21)):
        s.at.pop(spot)
    s.dots("#dfe6e8", (6, 9), (5, 11), (5, 12), (8, 7), (9, 6))


@item("Steel-tipped boathook")
def _(s):
    s.part(WOOD, line((3, 28), (22, 9), w=4)).dots("#4a2a14", (8, 22), (13, 18), (18, 13))
    s.part(IRON, line((20, 11), (28, 2), w=4)).part(IRON, arc(17, 6, 29, 18, 330, 130, 3))
    s.part(RED, line((5, 26), (8, 23), w=4), edge=False)


@item("Old canteen apron")
def _(s):
    s.part(CREAM, line((1, 8), (30, 8), w=3), line((3, 9), (1, 18)), line((28, 9), (30, 18)))
    s.part(CREAM, poly((6, 9), (25, 9), (28, 28), (24, 30), (7, 30), (3, 28)))
    s.dots("#cc7a6a", *[(x, y) for x in (8, 12, 19, 23) for y in range(11, 29)])
    s.part(CREAM, box(10, 16, 21, 24)).dots("#cc7a6a", *[(x, 17) for x in range(11, 21)])
    s.flat("#b3925e", oval(21, 24, 25, 28), oval(6, 13, 8, 15))


# ---- Erika ----

@item("Field journal and plant press")
def _(s):
    s.part(WOOD, box(3, 19, 28, 22)).part(PAPER, box(4, 23, 27, 25)).part(WOOD, box(3, 26, 28, 29))
    s.part(LEATHER, box(7, 18, 9, 30)).part(LEATHER, box(22, 18, 24, 30)).part(BRASS, box(22, 23, 24, 25))
    s.part(PAPER, box(8, 4, 25, 17)).part(GREEN, box(6, 2, 23, 16)).part(MOSS, box(6, 2, 8, 16))
    s.part(GOLD, poly((12, 12), (13, 6), (19, 4), (18, 10))).dots("#7e4714", (12, 13), (13, 11), (14, 10), (15, 9), (16, 8), (17, 7))


@item("Herbal satchel")
def _(s):
    s.part(LEATHER, arc(3, 1, 28, 27, 180, 360))
    s.part(GREEN, oval(6, 4, 11, 14)).part(GREEN, oval(20, 5, 25, 14)).part(LAVENDER, oval(12, 2, 15, 12)).part(GOLD, oval(16, 5, 20, 10))
    s.part(LEATHER, box(3, 13, 28, 29)).part(RUST, poly((3, 12), (28, 12), (26, 21), (5, 21)))
    s.part(BRASS, box(14, 19, 17, 24)).flat("#6fa84a", oval(8, 14, 11, 18)).dots("#1f4427", (9, 18), (10, 16))


@item("Mortar and pestle")
def _(s):
    s.part(WOOD, line((17, 14), (26, 3), w=5)).part(STONE, oval(3, 10, 28, 17)).flat("#41763a", oval(5, 11, 26, 16))
    s.dots("#b5dc7c", (9, 13), (13, 14), (20, 14), (23, 13)).part(WOOD, line((17, 14), (21, 9), w=5))
    s.part(STONE, box(3, 14, 28, 17), oval(4, 8, 27, 27), box(9, 26, 22, 30), cut=[box(0, 0, 31, 11), oval(5, 9, 26, 15)])
    s.dots("#76746a", (8, 20), (13, 22), (21, 19), (17, 24))


@item("Foraging tools")
def _(s):
    s.part(IRON, line((21, 8), (17, 14), w=2)).part(IRON, poly((19, 9), (22, 2), (29, 2), (29, 9), (23, 12)))
    s.part(WOOD, line((4, 28), (16, 15), w=5))
    s.part(IRON, line((8, 9), (15, 16)), line((3, 7), (9, 11)), line((8, 2), (10, 9)), line((3, 2), (9, 9)))
    s.part(RUST, line((16, 17), (27, 28), w=5))


@item("Charms and talismans")
def _(s):
    s.part(LEATHER, arc(3, -8, 28, 17, 10, 170))
    s.part(IRON, oval(11, 16, 21, 28), cut=[oval(14, 15, 22, 25)])
    s.part(WOOD, oval(4, 14, 9, 19)).dots("#4a2a14", (6, 16), (7, 17))
    s.part(GREEN, poly((23, 14), (27, 17), (27, 23), (24, 26), (21, 21))).dots("#1f4427", (24, 17), (24, 19), (24, 21), (24, 23))
    s.part(WHITE, poly((6, 20), (9, 23), (7, 30), (4, 26))).dots("#6a6670", (6, 23), (6, 25), (6, 27))
    s.part(RUST, oval(14, 15, 17, 18))


@item("Seeds from near and far")
def _(s):
    s.part(PAPER, poly((5, 3), (22, 1), (24, 23), (7, 25))).part(RED, poly((5, 3), (22, 1), (22, 6), (5, 8)), edge=False)
    s.flat("#41763a", line((15, 20), (15, 13), w=1)).part(GREEN, oval(9, 10, 14, 14)).part(GREEN, oval(16, 9, 21, 13)).flat("#875429", box(11, 20, 19, 21))
    for x, y in ((6, 27), (13, 28), (21, 26), (27, 23), (26, 29)):
        s.part(WOOD, oval(x - 2, y - 1, x + 2, y + 1))


@item("Travel pack")
def _(s):
    s.part(BLACK, oval(10, 3, 21, 14), poly((10, 7), (10, 0), (14, 4)), poly((21, 7), (21, 0), (17, 4)))
    s.dots("#ffd24a", (13, 7), (18, 7)).dots("#e07a92", (15, 9), (16, 9))
    s.part(LEATHER, box(6, 13, 25, 30)).part(GREEN, box(3, 11, 28, 15), oval(1, 10, 6, 16), oval(25, 10, 30, 16)).dots("#1f4427", (3, 13), (28, 13))
    s.part(RUST, box(6, 17, 25, 21)).part(LEATHER, box(9, 23, 22, 29)).part(BRASS, box(10, 19, 11, 22)).part(BRASS, box(20, 19, 21, 22))


@item("The Remembering Seed")
def _(s):
    s.part(MOSS, oval(6, 7, 25, 30), poly((9, 13), (22, 13), (16, 2)))
    s.flat("#d8ff9a", arc(10, 13, 21, 25, 90, 400, 1), arc(13, 16, 19, 22, 60, 330, 1)).dots("#ffffff", (16, 19), (15, 19))
    s.dots("#a9b678", (15, 6), (14, 8)).glow("#b5ea6c", (3, 12), (28, 12), (2, 21), (29, 21), (6, 5), (25, 5), (4, 28), (27, 28)).glow("#eaffc0", (16, 0), (1, 16), (30, 16))


@item("Mushroom knife with a brush")
def _(s):
    s.part(IRON, poly((17, 12), (20, 15), (28, 11), (30, 2), (25, 8)))
    s.part(WOOD, line((8, 23), (18, 13), w=5)).part(CREAM, poly((6, 21), (10, 25), (5, 30), (1, 26)))
    s.dots("#75603f", (4, 27), (6, 27), (5, 25), (3, 26))
    s.part(CREAM, box(22, 23, 25, 30)).part(RUST, oval(17, 16, 30, 27), cut=[box(16, 24, 31, 28)]).dots("#fff6dc", (21, 19), (25, 20), (27, 22), (20, 22))


@item("Tin of all-purpose salve")
def _(s):
    s.part(IRON, oval(10, 1, 29, 19)).part(GREEN, oval(13, 4, 26, 16)).part(WHITE, box(18, 6, 21, 14), box(15, 9, 24, 11), edge=False)
    s.part(IRON, box(2, 19, 23, 25), oval(2, 20, 23, 30)).part(IRON, oval(2, 13, 23, 24)).part(GREEN, oval(4, 15, 21, 22))
    s.dots("#b5dc7c", (9, 17), (10, 18), (12, 18), (13, 17), (15, 19), (16, 19)).glow("#8fae5a", (4, 9), (5, 8), (4, 7), (5, 6), (8, 10), (9, 9), (8, 8))


@item("Rain-catch flask")
def _(s):
    s.part(BRASS, poly((8, 6), (23, 6), (18, 12), (13, 12))).flat("#4a9fcb", box(10, 6, 21, 7))
    s.part(TEAL, oval(6, 13, 25, 31), box(12, 12, 19, 16), cut=[box(0, 30, 31, 31)]).part(LEATHER, box(6, 20, 25, 23), edge=False)
    s.part(BLACK, box(13, 12, 18, 14)).dots("#a6e6d8", (9, 17), (10, 16), (8, 18)).part(BRASS, box(14, 19, 17, 24))
    s.glow("#8fd4ee", (12, 1), (12, 2), (16, 2), (16, 3), (20, 0), (20, 1), (5, 4), (5, 5), (27, 5), (27, 6))


# ---- Quinlan ----

@item("Grapevine staff")
def _(s):
    s.part(WOOD, line((12, 31), (13, 9), w=4)).part(WOOD, arc(9, 0, 24, 13, 150, 440, 4))
    s.part(GREEN, line((9, 28), (17, 24))).part(GREEN, line((9, 20), (17, 16)))
    s.part(GREEN, oval(3, 23, 9, 28)).part(GREEN, oval(3, 11, 10, 17)).part(GREEN, oval(17, 10, 24, 15))
    for x, y in ((18, 17), (22, 17), (26, 17), (20, 21), (24, 21), (22, 25)):
        s.part(PURPLE, oval(x - 2, y - 2, x + 2, y + 2)).dots("#e9d0ff", (x - 1, y - 1))


@item("Spellbook")
def _(s):
    s.part(PAPER, box(6, 5, 28, 29)).part(PURPLE, box(3, 2, 26, 27)).part(PURPLE, box(3, 2, 6, 27))
    s.part(BRASS, box(22, 2, 26, 5)).part(BRASS, box(22, 24, 26, 27)).part(BRASS, box(24, 13, 29, 16))
    s.part(GOLD, oval(9, 9, 20, 21)).flat(INK, oval(11, 13, 13, 15), oval(16, 13, 18, 15), arc(11, 12, 18, 19, 20, 160, 1))
    s.glow("#cfa3ec", (30, 2), (29, 9), (30, 21))


@item("Mask collection and performance kit")
def _(s):
    s.part(BLUE, box(13, 2, 29, 12), oval(13, 5, 29, 22))
    s.flat(INK, box(16, 7, 18, 9), box(24, 7, 26, 9), arc(17, 14, 25, 22, 200, 340, 2)).dots("#e2f8ff", (25, 10), (25, 11), (25, 13))
    s.part(RED, line((18, 21), (23, 24), (21, 30))).part(RED, line((29, 6), (30, 15)))
    s.part(GOLD, box(2, 9, 19, 19), oval(2, 12, 19, 30))
    s.flat(INK, oval(4, 13, 8, 17), oval(13, 13, 17, 17)).flat("#ffd24a", box(5, 16, 7, 17), box(14, 16, 16, 17))
    s.flat(INK, poly((5, 20), (16, 20), (13, 25), (8, 25))).flat("#cc4b3a", box(9, 24, 12, 25))


@item("Token of Dionysus")
def _(s):
    s.part(GOLD, oval(2, 2, 29, 29)).part(BRASS, oval(5, 5, 26, 26))
    s.part(GREEN, oval(10, 6, 16, 11)).part(GREEN, oval(16, 7, 21, 11))
    for x, y in ((11, 13), (15, 13), (19, 13), (13, 17), (17, 17), (15, 21)):
        s.part(PURPLE, oval(x - 2, y - 2, x + 2, y + 2)).dots("#e9d0ff", (x - 1, y - 1))
    s.dots("#fff7b8", (7, 9), (6, 11), (24, 20), (23, 22)).glow("#ffffff", (28, 3), (29, 2), (27, 2), (28, 1))


@item("Charms and ritual jewelry")
def _(s):
    s.part(BRASS, arc(5, -10, 26, 14, 10, 170)).part(BRASS, poly((15, 10), (22, 17), (15, 25), (9, 17))).part(PURPLE, poly((15, 13), (19, 17), (15, 22), (12, 17)))
    s.dots("#ffffff", (14, 16), (15, 15))
    s.part(IRON, oval(1, 20, 11, 30), cut=[oval(4, 23, 8, 27)]).part(ROSE, oval(4, 17, 8, 21))
    s.part(BRASS, oval(20, 20, 30, 30), cut=[oval(23, 23, 27, 27)]).part(TEAL, oval(23, 18, 27, 22))


@item("Component satchel")
def _(s):
    s.part(TEAL, poly((7, 12), (8, 3), (11, 1), (13, 4), (13, 12))).part(GLASS, box(18, 4, 22, 13)).part(ROSE, box(18, 7, 22, 13), edge=False).part(WOOD, box(19, 1, 21, 3))
    s.part(PURPLE, poly((8, 12), (23, 12), (28, 20), (27, 28), (22, 30), (9, 30), (4, 28), (3, 20)))
    s.part(PURPLE, poly((5, 9), (10, 12), (15, 10), (20, 12), (26, 9), (23, 15), (8, 15))).part(BRASS, box(8, 14, 23, 15)).part(BRASS, line((20, 15), (23, 21)))
    s.part(GOLD, oval(11, 19, 18, 26), cut=[oval(14, 18, 20, 24)])


@item("Eclectic curios")
def _(s):
    s.part(BRASS, oval(2, 2, 10, 10), box(5, 10, 7, 20), box(7, 15, 10, 16), box(7, 18, 10, 20), cut=[oval(5, 5, 7, 7)])
    s.part(WHITE, oval(14, 2, 28, 15)).part(GREEN, oval(18, 5, 25, 12)).flat(INK, oval(20, 7, 23, 10)).dots("#ffffff", (20, 7))
    s.part(ROSE, poly((3, 28), (6, 22), (11, 21), (14, 25), (14, 29), (8, 30))).dots("#a84866", (7, 24), (7, 25), (8, 27), (10, 23), (11, 25), (11, 27))
    s.part(RED, box(18, 18, 29, 29)).dots("#ffffff", (20, 20), (21, 20), (20, 21), (21, 21), (26, 26), (27, 26), (26, 27), (27, 27), (23, 23), (24, 23), (23, 24), (24, 24))


@item("The Understudy")
def _(s):
    s.part(PURPLE, line((6, 10), (1, 17), (4, 23), (1, 30))).part(PURPLE, line((25, 10), (30, 17), (27, 23), (30, 30)))
    s.part(WHITE, oval(5, 2, 26, 24), oval(8, 10, 23, 30))
    s.flat(INK, oval(8, 11, 13, 15), oval(18, 11, 23, 15)).dots("#ece8e0", (8, 15), (9, 15), (22, 15), (23, 15))
    s.dots("#bdb8b4", (8, 9), (9, 8), (10, 8), (11, 8), (12, 8), (19, 8), (20, 8), (21, 8), (22, 8), (23, 9), (16, 16), (16, 17), (16, 18), (15, 19), (14, 19))
    s.dots("#a84866", *[(x, 24) for x in range(13, 19)], (12, 23), (19, 23)).dots("#e07a92", *[(x, 25) for x in range(14, 18)])


@item("Coat with too many buttons")
def _(s):
    s.part(ROSE, poly((9, 5), (3, 12), (1, 25), (6, 26), (10, 14))).part(ROSE, poly((22, 5), (28, 12), (30, 25), (25, 26), (21, 14)))
    s.part(ROSE, poly((9, 4), (22, 4), (22, 16), (26, 30), (5, 30), (9, 16))).flat("#5a2038", poly((12, 3), (19, 3), (16, 10)), *[box(15, 10, 15, 29)])
    s.part(PURPLE, poly((8, 3), (12, 2), (15, 10), (10, 12))).part(PURPLE, poly((23, 3), (19, 2), (16, 10), (21, 12)))
    s.dots("#ffd24a", *[(x, y) for y in range(13, 30, 3) for x in (13, 18)], *[(x, y) for y in (15, 18, 21, 24, 27) for x in (10, 21)], (3, 23), (5, 24), (28, 23), (26, 24))


@item("Solar string lights")
def _(s):
    s.part(BLACK, arc(1, -12, 20, 9, 5, 170), arc(12, 1, 31, 20, 10, 170), arc(1, 5, 20, 27, 20, 180))
    for x, y, colours in ((5, 8, GOLD), (12, 11, ROSE), (17, 20, GOLD), (23, 21, TEAL), (28, 16, GOLD), (4, 23, TEAL), (10, 28, GOLD)):
        s.part(colours, oval(x - 2, y - 2, x + 2, y + 3)).dots("#ffffff", (x - 1, y)).dots("#474d54", (x, y - 3))
    s.part(BLUE, box(19, 1, 29, 8)).dots("#a9cdea", *[(x, y) for x in (22, 26) for y in range(2, 8)])


@item("Sketchbook and grease pencils")
def _(s):
    s.part(PAPER, box(2, 4, 21, 29)).part(IRON, *[box(x, 1, x + 1, 5) for x in range(4, 21, 4)])
    s.flat(INK, arc(6, 11, 16, 21, 0, 360, 1), line((7, 12), (6, 8), (10, 11), w=1), line((12, 11), (16, 8), (15, 13), w=1), arc(9, 14, 14, 19, 20, 160, 1)).dots(INK, (9, 15), (13, 15))
    s.flat("#8d5bb8", line((5, 25), (9, 23), (13, 26), (18, 23), w=1))
    s.part(RED, line((22, 27), (28, 10), w=3)).part(PURPLE, line((25, 29), (30, 16), w=3)).dots("#fff6dc", (28, 8), (29, 8), (28, 9))


# ---- William ----

@item("The Bottomless Pockets")
def _(s):
    s.part(IRON, oval(5, 1, 10, 8), box(7, 8, 8, 15)).part(RED, box(13, 4, 16, 15)).part(GOLD, oval(12, 2, 17, 6))
    s.part(CREAM, arc(19, 3, 27, 17, 150, 400, 2))
    s.part(LEATHER, box(3, 11, 28, 24), poly((3, 24), (28, 24), (16, 31))).flat("#1a1030", oval(5, 11, 26, 17))
    s.dots("#cfa3ec", (8, 14), (12, 15), (18, 14), (23, 14)).dots("#ffffff", (15, 13), (20, 15))
    s.part(IRON, box(7, 10, 8, 14)).part(RED, box(13, 10, 16, 14)).dots("#e8c08a", *[(x, 20) for x in range(5, 28, 2)], *[(16 + d * k, 28 - k // 2) for k in range(2, 11, 2) for d in (-1, 1)])


@item("Traveling workshop and repair kit")
def _(s):
    s.part(WOOD, line((8, 15), (8, 4), w=3)).part(IRON, box(3, 2, 13, 6)).part(IRON, line((22, 15), (26, 4), w=3)).part(BRASS, line((15, 15), (17, 6), w=2))
    s.part(IRON, arc(9, 7, 22, 20, 180, 360))
    s.part(RED, box(2, 14, 29, 29)).part(RED, box(2, 14, 29, 18)).part(BRASS, box(6, 17, 9, 21)).part(BRASS, box(22, 17, 25, 21)).part(CREAM, box(13, 21, 18, 26))


@item("Camp cook kit and recipe journal")
def _(s):
    s.part(WOOD, line((17, 12), (25, 1), w=3)).part(IRON, oval(2, 7, 22, 14)).flat("#c96f36", oval(4, 8, 20, 13)).dots("#b5dc7c", (8, 10), (15, 11)).dots("#ffd24a", (11, 11), (17, 10))
    s.part(IRON, box(2, 11, 22, 24), oval(2, 19, 22, 27), cut=[oval(4, 6, 20, 13)]).part(BLACK, box(1, 14, 3, 17))
    s.part(PAPER, box(17, 17, 30, 30)).part(GREEN, box(15, 15, 28, 28)).part(CREAM, box(18, 18, 25, 22)).dots("#cc4b3a", (20, 19), (21, 20), (22, 20), (23, 19))


@item("Mandolin")
def _(s):
    s.part(WOOD, line((16, 15), (27, 4), w=4)).part(BLACK, poly((24, 4), (27, 1), (30, 4), (27, 7)))
    s.part(RUST, oval(2, 12, 19, 29), poly((8, 12), (17, 11), (20, 14), (19, 23))).flat(INK, oval(9, 16, 14, 21))
    s.dots("#ffe9a0", *[(x, 31 - x) for x in range(6, 26)], *[(x + 1, 31 - x) for x in range(7, 26)])
    s.part(BLACK, line((4, 22), (9, 27))).dots("#e8b878", (29, 7), (23, 2), (30, 6))


@item("Rope, chain and fasteners")
def _(s):
    s.part(CREAM, oval(2, 1, 23, 20), cut=[oval(9, 7, 16, 14)]).part(CREAM, oval(5, 4, 20, 17), cut=[oval(9, 7, 16, 14)])
    s.dots("#c0a578", *[(x, y) for x, y in pixels(oval(2, 1, 23, 20)) - pixels(oval(8, 6, 17, 15)) if (x + y) % 4 == 0])
    for x, y in ((25, 9), (25, 15), (21, 20), (15, 22)):
        s.part(IRON, oval(x - 3, y - 3, x + 3, y + 4), cut=[box(x - 1, y - 1, x + 1, y + 2)])
    s.part(BRASS, box(3, 21, 9, 24), box(5, 24, 7, 30)).dots("#5e3a17", (5, 26), (6, 26), (5, 28), (6, 28))


@item("Useful bits")
def _(s):
    gear(s, 9, 9, BRASS, 7)
    s.flat("#66747c", *[line((20, y + 3), (27, y + 1), w=1) for y in (2, 5, 8)]).flat("#dfe6e8", *[line((20, y), (27, y + 1), w=1) for y in (2, 5, 8, 11)])
    s.part(IRON, poly((5, 19), (11, 19), (14, 24), (11, 29), (5, 29), (2, 24))).flat(INK, oval(6, 22, 10, 26))
    s.part(RED, oval(17, 16, 28, 25)).dots(INK, (21, 19), (24, 19), (21, 22), (24, 22)).part(COPPER, line((17, 28), (21, 27), (25, 29), (30, 28)))


@item("The Agreeable Wrench")
def _(s):
    s.part(IRON, line((7, 25), (21, 11), w=6)).part(IRON, oval(16, 2, 29, 15), cut=[poly((21, 9), (24, 11), (31, 3), (27, 0))])
    s.part(IRON, oval(1, 20, 12, 31), cut=[oval(5, 24, 8, 27)])
    s.flat("#66747c", line((11, 21), (17, 15), w=1))
    s.glow("#ffd24a", (12, 5), (11, 7), (11, 9), (12, 11), (8, 4), (7, 7), (7, 10), (8, 13), (26, 18), (24, 20), (22, 20), (20, 19), (28, 21), (25, 24), (22, 24), (19, 23))


@item("Cast-iron pan")
def _(s):
    s.part(BLACK, line((18, 13), (28, 3), w=5)).dots("#181b20", (27, 4), (28, 4), (27, 5))
    s.part(BLACK, oval(1, 8, 23, 30)).part(BLACK, oval(4, 11, 20, 27)).flat("#2f343a", oval(5, 12, 19, 26))
    s.part(WHITE, oval(7, 14, 17, 23)).part(GOLD, oval(10, 16, 14, 20))


@item("Jar of secret spice mix")
def _(s):
    jar(s, 6, 8, 25, 30, RUST, BLACK, 3)
    s.dots("#f5a183", (9, 13), (14, 12), (20, 13), (22, 27), (11, 28)).dots("#4a2114", (11, 12), (17, 13), (23, 14), (15, 28), (19, 27))
    s.part(PAPER, box(8, 15, 23, 25), edge=True)
    s.flat(INK, box(10, 17, 10, 23), box(14, 17, 14, 23), line((10, 17), (14, 23), w=1), box(17, 19, 17, 22), box(20, 19, 20, 22), box(18, 18, 19, 18), box(18, 23, 19, 23))


@item("Folding camp stool")
def _(s):
    s.part(WOOD, line((6, 11), (25, 29), w=3)).part(WOOD, line((25, 11), (6, 29), w=3)).part(BRASS, box(14, 18, 17, 21))
    s.part(GREEN, box(3, 6, 28, 9), poly((3, 9), (28, 9), (22, 13), (9, 13))).part(WOOD, box(2, 4, 29, 6)).dots("#b5dc7c", *[(x, 9) for x in range(6, 27, 3)])


# ---- For things found in play that have no picture of their own ----

@item("Any thing")
def _(s):
    s.part(CREAM, box(4, 9, 27, 29)).part(CREAM, poly((4, 9), (27, 9), (23, 15), (8, 15))).part(RED, box(14, 9, 17, 29)).part(RED, box(4, 19, 27, 21))
    s.part(RED, oval(7, 2, 15, 9), cut=[oval(10, 4, 13, 7)]).part(RED, oval(16, 2, 24, 9), cut=[oval(18, 4, 21, 7)]).part(RED, box(14, 6, 17, 10))


@item("Any lantern")
def _(s):
    s.part(BLACK, arc(9, 1, 22, 15, 180, 360)).flat("#ffd24a", box(10, 11, 21, 25)).flat("#fff3a8", box(12, 13, 19, 24))
    flame(s, 15, 19)
    s.part(BLACK, poly((8, 11), (23, 11), (19, 7), (12, 7))).part(BLACK, box(8, 25, 23, 29)).part(BLACK, box(9, 12, 10, 24), edge=False).part(BLACK, box(21, 12, 22, 24), edge=False)


@item("Any map")
def _(s):
    s.part(PAPER, box(3, 6, 28, 26)).part(PAPER, box(2, 3, 29, 7)).part(PAPER, box(2, 25, 29, 29))
    s.flat("#4a9fcb", line((20, 9), (17, 14), (21, 19), (18, 23), w=2)).dots("#875429", (6, 11), (8, 12), (10, 13), (12, 15), (12, 17), (11, 19))
    s.flat("#cc4b3a", line((7, 19), (11, 23), w=1), line((11, 19), (7, 23), w=1)).part(GREEN, poly((22, 14), (27, 14), (25, 9)))


@item("Any key")
def _(s):
    s.part(BRASS, line((13, 18), (28, 3), w=4), line((22, 9), (27, 13), w=3), line((26, 5), (30, 9), w=3)).part(BRASS, oval(2, 14, 17, 29), cut=[oval(6, 18, 13, 25)])


@item("Any letter")
def _(s):
    s.part(PAPER, box(2, 7, 29, 26)).part(PAPER, poly((2, 7), (29, 7), (16, 18))).part(RED, oval(12, 14, 19, 21)).dots("#f5a183", (15, 16), (16, 17), (15, 18))


@item("Any book")
def _(s):
    s.part(PAPER, box(7, 5, 27, 29)).part(RUST, box(4, 2, 25, 26)).part(RUST, box(4, 2, 7, 26)).part(BRASS, box(11, 6, 21, 12)).dots("#5e3a17", *[(x, 9) for x in range(13, 20)])


@item("Any rope")
def _(s):
    s.part(CREAM, oval(2, 3, 27, 27), cut=[oval(10, 10, 19, 19)]).part(CREAM, oval(6, 7, 23, 23), cut=[oval(10, 10, 19, 19)])
    s.dots("#c0a578", *[(x, y) for x, y in pixels(oval(2, 3, 27, 27)) - pixels(oval(9, 9, 20, 20)) if (x + y) % 4 == 0]).part(CREAM, line((20, 24), (29, 29), w=3))


@item("Any food")
def _(s):
    s.part(WOOD, oval(1, 5, 23, 22)).flat("#e8b878", line((7, 8), (10, 13), w=2), line((12, 7), (15, 12), w=2), line((17, 8), (19, 12), w=2))
    s.part(RED, oval(14, 14, 29, 29)).part(WOOD, line((22, 15), (24, 10))).part(GREEN, oval(24, 9, 29, 13)).dots("#ffffff", (17, 18), (17, 19), (18, 17))


@item("Any bottle")
def _(s):
    s.part(TEAL, oval(6, 11, 25, 30), box(13, 5, 18, 14)).part(ROSE, oval(8, 17, 23, 28), cut=[box(0, 0, 31, 19)], edge=False).part(WOOD, box(13, 1, 18, 5)).dots("#ffffff", (10, 16), (9, 17), (9, 18), (13, 23), (18, 25))


@item("Any coins")
def _(s):
    for y in (26, 22, 18):
        s.part(GOLD, oval(2, y - 4, 19, y + 4))
    s.part(GOLD, oval(14, 9, 29, 24)).part(BRASS, oval(17, 12, 26, 21)).dots("#fff7b8", (21, 14), (21, 15), (20, 16), (22, 16), (21, 17), (21, 18))


@item("Any tool")
def _(s):
    s.part(WOOD, line((4, 28), (20, 12), w=4)).part(IRON, poly((12, 7), (17, 2), (29, 14), (24, 19))).part(IRON, line((13, 3), (10, 7), w=3))


@item("Any blade")
def _(s):
    s.part(IRON, poly((10, 17), (14, 21), (29, 7), (30, 1), (24, 2))).flat("#66747c", line((13, 18), (27, 4), w=1)).part(BRASS, line((7, 15), (16, 24), w=4)).part(LEATHER, line((3, 28), (10, 21), w=4))


@item("Any clothing")
def _(s):
    s.part(BLUE, poly((10, 4), (2, 10), (6, 17), (10, 14))).part(BLUE, poly((21, 4), (29, 10), (25, 17), (21, 14))).part(BLUE, poly((10, 4), (21, 4), (22, 29), (9, 29)))
    s.flat("#1e3557", oval(12, 1, 19, 8)).dots("#ffe9a0", (15, 12), (15, 17), (15, 22), (15, 27))


@item("Any bag")
def _(s):
    s.part(LEATHER, poly((10, 11), (21, 11), (28, 20), (27, 28), (22, 30), (9, 30), (4, 28), (3, 20))).part(LEATHER, poly((7, 4), (12, 6), (16, 3), (20, 6), (25, 4), (21, 11), (10, 11))).part(RED, box(9, 10, 22, 12)).part(RED, line((19, 12), (22, 19)))


@item("Any stone")
def _(s):
    s.part(STONE, poly((3, 22), (8, 9), (17, 4), (26, 10), (29, 22), (22, 28), (8, 28))).flat("#d8d5c8", poly((9, 11), (17, 6), (18, 12), (11, 16))).dots("#434239", (20, 18), (21, 19), (21, 20), (22, 21), (10, 22), (11, 23)).part(GREEN, oval(4, 22, 13, 28))


@item("Any gem")
def _(s):
    s.part(TEAL, poly((8, 5), (23, 5), (30, 13), (16, 29), (1, 13))).flat("#a6e6d8", poly((8, 6), (13, 6), (11, 12), (4, 12))).flat("#2c7774", poly((21, 14), (28, 14), (17, 27)))
    s.dots("#153f46", *[(x, 13) for x in range(3, 29)]).dots("#ffffff", (8, 8), (7, 9), (9, 7)).glow("#ffffff", (28, 3), (27, 4), (28, 4), (29, 4), (28, 5))


@item("Any feather")
def _(s):
    s.part(WHITE, poly((8, 24), (7, 14), (17, 4), (28, 2), (27, 13), (17, 23))).flat("#6a6670", line((3, 29), (24, 6), w=1)).dots("#6a6670", (9, 17), (10, 18), (19, 21), (18, 20), (15, 8), (16, 9)).part(BLUE, poly((20, 4), (28, 2), (27, 11)), edge=False)


@item("Any plant")
def _(s):
    s.flat("#41763a", line((15, 30), (15, 12), w=2)).part(GREEN, oval(4, 18, 14, 25)).part(GREEN, oval(17, 15, 27, 22))
    for x, y in ((15, 3), (21, 7), (19, 13), (12, 13), (9, 7)):
        s.part(ROSE, oval(x - 3, y - 2, x + 4, y + 4))
    s.part(GOLD, oval(13, 7, 18, 12))


@item("Any bell")
def _(s):
    s.part(BRASS, oval(13, 1, 18, 7)).part(IRON, oval(12, 23, 19, 30)).part(BRASS, oval(8, 4, 23, 20), poly((8, 12), (23, 12), (28, 25), (3, 25))).dots("#fff7c8", (11, 9), (10, 11), (10, 12), (10, 13))


@item("Any box")
def _(s):
    s.part(WOOD, box(3, 14, 28, 28)).part(WOOD, box(3, 5, 28, 14), cut=[box(3, 5, 4, 6), box(27, 5, 28, 6)]).part(IRON, box(7, 5, 9, 28)).part(IRON, box(22, 5, 24, 28)).part(BRASS, box(13, 11, 18, 18)).dots(INK, (15, 14), (16, 14), (15, 15), (16, 15), (15, 16))


@item("Any shell")
def _(s):
    s.part(ROSE, poly((13, 28), (18, 28), (29, 14), (25, 6), (16, 3), (7, 6), (2, 14)))
    s.flat("#a84866", *[line((15, 27), end, w=1) for end in ((6, 9), (11, 6), (16, 5), (21, 6), (26, 9))]).part(ROSE, box(11, 26, 20, 29))


@item("Any machine")
def _(s):
    gear(s, 12, 13, BRASS, 10)
    gear(s, 24, 24, IRON, 6)


# The first word here that is in a thing's name decides its picture, so the telling words come first.
WORDS = {
    "any-lantern": "lantern lamp candle torch light",
    "any-key": "key keys",
    "any-letter": "letter envelope note message invitation ticket postcard contract",
    "any-map": "map chart scroll",
    "any-book": "book journal notebook diary ledger logbook",
    "any-bell": "bell bells chime",
    "any-rope": "rope cord line twine string net",
    "any-coins": "coin coins token tokens medal button buttons",
    "any-feather": "feather feathers quill",
    "any-shell": "shell shells",
    "any-blade": "knife sword blade dagger axe",
    "any-bottle": "bottle flask vial potion jar tonic canteen",
    "any-food": "bread soup food apple plum plums pie cake cheese berries strudel",
    "any-clothing": "coat cloak shirt hat boots boot gloves scarf apron jacket",
    "any-gem": "gem crystal ring necklace amulet pendant charm",
    "any-stone": "stone rock pebble brick",
    "any-plant": "flower flowers herb herbs seed seeds plant leaf mushroom mushrooms branch root",
    "any-tool": "hammer wrench tool tools saw screwdriver hook crowbar",
    "any-machine": "gear gears machine engine clock radio watch device spring",
    "any-bag": "bag sack pouch satchel pack purse",
    "any-box": "box chest crate tin case",
}


def written():
    return json.loads(LIST.read_text(encoding="utf-8")) if LIST.exists() else {}


def write(painted):
    rows = {
        "pictures": sorted(PICTURES), "painted": sorted(painted),
        "words": [[word, name] for name, words in WORDS.items() for word in words.split()], "other": "any-thing",
    }
    lines = ",\n".join(f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in rows.items())
    LIST.write_text(f"{{\n{lines}\n}}\n", encoding="utf-8")


def main(args):
    painted = set(written().get("painted", []))
    if args[:1] == ["--painted"]:
        source, name = args[1], slug(args[2])
        image = ImageOps.fit(ImageOps.exif_transpose(Image.open(source)).convert("RGB"), (640, 640), Image.LANCZOS)
        (ART / "painted").mkdir(parents=True, exist_ok=True)
        image.save(ART / "painted" / f"{name}.webp", quality=82, method=6)
        return write(painted | {name})
    ART.mkdir(parents=True, exist_ok=True)
    drawn = {}
    for name, draw in PICTURES.items():
        sprite = Sprite()
        draw(sprite)
        drawn[name] = sprite.image()
        drawn[name].save(ART / f"{name}.webp", lossless=True, exact=False)
    write(painted)
    if args:
        across, cell, big = 9, 150, 4
        sheet = Image.new("RGB", (across * cell, -(-len(drawn) // across) * cell), "#f6efdf")
        pen = ImageDraw.Draw(sheet)
        for i, (name, image) in enumerate(drawn.items()):
            x, y = i % across * cell, i // across * cell
            image = image.resize((SIZE * big, SIZE * big), Image.NEAREST)
            sheet.paste(image, (x + 11, y + 2), image)
            pen.text((x + cell / 2, y + cell - 12), name[:24], fill="#241a1e", anchor="mm")
        sheet.save(args[0])
    print(len(drawn), "pictures")


if __name__ == "__main__":
    main(sys.argv[1:])
