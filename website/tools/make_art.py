"""Draws art/hero.svg, art/map-old.svg and art/map-found.svg.

The map is plotted from real latitudes and longitudes, simplified. BOUNDS must
match "bounds" in public/data/world.json, which the page uses to place pins.
Run: python3 website/tools/make_art.py
"""
import math, random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "public" / "art"
W, H = 960, 1000
BOUNDS = dict(north=45.665, south=45.475, west=-122.86, east=-122.60)


def xy(lat, lon):
    return ((lon - BOUNDS["west"]) / (BOUNDS["east"] - BOUNDS["west"]) * W,
            (BOUNDS["north"] - lat) / (BOUNDS["north"] - BOUNDS["south"]) * H)


def curve(pts):
    """Smooth path through every point (Catmull-Rom as cubic Beziers)."""
    p = [pts[0], *pts, pts[-1]]
    d = "M%.0f %.0f" % pts[0]
    for i in range(1, len(p) - 2):
        a, b, c, e = p[i - 1:i + 3]
        d += "C%.0f %.0f %.0f %.0f %.0f %.0f" % (
            b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6,
            c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6, *c)
    return d


def line(*ll):
    return [xy(*p) for p in ll]


WILLAMETTE = line((45.455, -122.664), (45.4643, -122.6655), (45.482, -122.669), (45.492, -122.668),
    (45.5012, -122.664), (45.5075, -122.6693), (45.5132, -122.6702), (45.5177, -122.6698),
    (45.5231, -122.6675), (45.5276, -122.669), (45.5317, -122.674), (45.5378, -122.683),
    (45.546, -122.695), (45.5535, -122.709), (45.5615, -122.7225), (45.570, -122.7355),
    (45.5776, -122.747), (45.5815, -122.756), (45.5852, -122.7646), (45.595, -122.776),
    (45.608, -122.787), (45.620, -122.792), (45.632, -122.788), (45.643, -122.776), (45.653, -122.762))
CHANNEL = line((45.618, -122.793), (45.627, -122.805), (45.640, -122.812), (45.655, -122.822), (45.68, -122.835))
COLUMBIA = line((45.598, -122.585), (45.602, -122.61), (45.609, -122.64), (45.6175, -122.6755),
    (45.6248, -122.6915), (45.637, -122.715), (45.650, -122.745), (45.661, -122.765), (45.69, -122.772))
LAGOON = line((45.5735, -122.736), (45.5685, -122.7215), (45.563, -122.708))
RIDGE = [(45.488, -122.715), (45.50, -122.712), (45.518, -122.722), (45.533, -122.737), (45.545, -122.757),
         (45.558, -122.778), (45.572, -122.798), (45.585, -122.818), (45.60, -122.838), (45.613, -122.855)]
BRIDGES = [(45.5012, -122.664), (45.5132, -122.6702), (45.5177, -122.6698), (45.5231, -122.6675), (45.5276, -122.669),
           (45.5317, -122.674), (45.5378, -122.683), (45.5776, -122.747), (45.5852, -122.7646)]
COLUMBIA_BRIDGES = [(45.6175, -122.6755), (45.6248, -122.6915)]


def fir(x, y, h, dark, light):
    w = h * .27
    body = "M{x:.0f} {t:.0f}l{a:.0f} {b:.0f}h-{c:.0f}l{d:.0f} {e:.0f}H{l:.0f}l{d:.0f} -{e:.0f}h-{c:.0f}Z".format(
        x=x, t=y - h, a=w, b=h * .55, c=w * .4, d=w * .75, e=h * .45, l=x - w * 1.35)
    side = "M{x:.0f} {t:.0f}L{l:.0f} {m:.0f}h{q:.0f}L{ll:.0f} {y:.0f}H{x:.0f}Z".format(
        x=x, t=y - h, l=x - w, m=y - h * .45, q=w * .4, ll=x - w * 1.35, y=y)
    return f'<path fill="{dark}" d="{body}"/><path fill="{light}" d="{side}"/>'


def map_svg(c):
    rnd = random.Random(7)
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}">',
         f'<rect width="{W}" height="{H}" fill="{c["land"]}"/>']
    # old street grid, east side, fading under the green
    for i in range(16):
        x, y = xy(45.5, -122.655 + i * .004)[0], 170 + i * 6
        o.append(f'<path d="M{x:.0f} {y + 60}V{H}" stroke="{c["grid"]}" stroke-width="2"/>')
    for i in range(13):
        y = 390 + i * 48
        x0 = 520 if y < 520 else 740
        o.append(f'<path d="M{x0} {y}H{W}" stroke="{c["grid"]}" stroke-width="2"/>')
    # soft meadows
    for _ in range(26):
        x, y = rnd.uniform(560, W), rnd.uniform(330, H)
        o.append(f'<ellipse cx="{x:.0f}" cy="{y:.0f}" rx="{rnd.uniform(26, 74):.0f}" ry="{rnd.uniform(16, 40):.0f}" fill="{c["meadow"]}"/>')
    hills = curve([xy(*p) for p in RIDGE])
    o.append(f'<path d="{hills}" fill="none" stroke="{c["hill"]}" stroke-width="190" stroke-linecap="round"/>')
    o.append(f'<path d="{hills}" fill="none" stroke="{c["hill2"]}" stroke-width="110" stroke-linecap="round"/>')
    water = [(COLUMBIA, 62), (WILLAMETTE, 27), (CHANNEL, 11), (LAGOON, 9)]
    for col, extra in ((c["bank"], 12), (c["water"], 0)):
        for pts, w in water:
            o.append(f'<path d="{curve(pts)}" fill="none" stroke="{col}" stroke-width="{w + extra}" stroke-linecap="round" stroke-linejoin="round"/>')
    for pts, w in water[:2]:
        for dx in (-w * .2, w * .22):
            o.append(f'<path d="{curve([(x + dx, y + dx * .6) for x, y in pts])}" fill="none" stroke="{c["ripple"]}" stroke-width="2" stroke-dasharray="26 34 9 48" stroke-linecap="round"/>')
    for lat, lon, rx, ry, rot in ((45.487, -122.6635, 8, 24, 0), (45.6135, -122.6905, 13, 62, -62)):  # Ross and Hayden islands
        x, y = xy(lat, lon)
        o.append(f'<ellipse cx="{x:.0f}" cy="{y:.0f}" rx="{rx}" ry="{ry}" transform="rotate({rot} {x:.0f} {y:.0f})" fill="{c["meadow"]}" stroke="{c["bank"]}" stroke-width="4"/>')
    for river, spots, half in ((WILLAMETTE, BRIDGES, 26), (COLUMBIA, COLUMBIA_BRIDGES, 46)):
        for spot in spots:
            x, y = xy(*spot)
            i = river.index((x, y))
            (ax, ay), (bx, by) = river[i - 1], river[i + 1]
            n = math.hypot(bx - ax, by - ay)
            dx, dy = -(by - ay) / n * half, (bx - ax) / n * half
            o.append(f'<path d="M{x - dx:.0f} {y - dy:.0f}L{x + dx:.0f} {y + dy:.0f}" stroke="{c["ink"]}" stroke-width="5" stroke-dasharray="7 5"/>')
    trees = []
    for lat, lon in RIDGE:
        x, y = xy(lat, lon)
        for _ in range(17):
            trees.append((x + rnd.gauss(0, 42), y + rnd.gauss(0, 34), rnd.uniform(26, 46)))
    for lat, lon, n in ((45.5115, -122.608, 7), (45.545, -122.612, 7), (45.578, -122.70, 5), (45.592, -122.735, 5), (45.565, -122.645, 5), (45.635, -122.63, 9), (45.645, -122.665, 8), (45.633, -122.835, 8)):
        x, y = xy(lat, lon)
        trees += [(x + rnd.gauss(0, 24), y + rnd.gauss(0, 14), rnd.uniform(22, 34)) for _ in range(n)]
    river = WILLAMETTE + CHANNEL
    trees = [t for t in trees if min(math.dist(t[:2], r) for r in river) > 44]
    for x, y, h in sorted(trees, key=lambda t: t[1]):
        o.append(fir(x, y, h, c["fir"], c["fir2"]))
    o.append("</svg>")
    return "".join(o)


OLD = dict(land="#c9dcd6", grid="#b6cdc7", meadow="#bfd5ce", hill="#b3cdc5", hill2="#a5c3bb", bank="#e4efeb",
           water="#8fb9bb", ripple="#b4d3d3", ink="#3f6d6d", fir="#7ba69d", fir2="#92b8af")
FOUND = dict(land="#a9c46a", grid="#97b45c", meadow="#bcd37d", hill="#7fa94f", hill2="#5f9146", bank="#f3e7b8",
             water="#2b8a94", ripple="#7cc6c4", ink="#7a2440", fir="#1f5a3f", fir2="#3b7f4f")


def hero_svg():
    rnd = random.Random(21)
    D = "#10372f"
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900"><defs>'
         '<linearGradient id="s" x2="0" y2="1"><stop stop-color="#6fb7b4"/><stop offset=".6" stop-color="#d9e6c3"/><stop offset=".8" stop-color="#f7d9c6"/></linearGradient>'
         '<linearGradient id="r" x2="0" y2="1"><stop stop-color="#b9d6c0"/><stop offset="1" stop-color="#1f6b70"/></linearGradient>'
         '<linearGradient id="t" x2="1"><stop stop-color="#8cc0a4"/><stop offset=".45" stop-color="#4b8d79"/><stop offset="1" stop-color="#2a6358"/></linearGradient>'
         '</defs><rect width="1600" height="900" fill="url(#s)"/><circle cx="1090" cy="300" r="92" fill="#fff3d6"/>']

    def ridge(base, amp, col, light, size, n, seed):
        r = random.Random(seed)
        f = lambda x: base - amp * math.sin(x / 260 + seed) - amp * .5 * math.sin(x / 97 + seed * 2)
        o.append(f'<path fill="{col}" d="M0 900V{f(0):.0f}' + "".join(f"L{x} {f(x):.0f}" for x in range(0, 1601, 40)) + 'V900Z"/>')
        for i in range(n):
            x = i * 1600 / n + r.uniform(-12, 12)
            o.append(fir(x, f(x) + size * .35, size * r.uniform(.6, 1.25), col, light))
    ridge(520, 46, "#a9cdbb", "#b9d8c6", 40, 60, 1)
    ridge(585, 36, "#79ae9a", "#8cbda8", 58, 52, 4)
    ridge(640, 20, "#4d8a74", "#5f9b83", 70, 44, 2)
    o.append('<rect y="672" width="1600" height="228" fill="url(#r)"/>')
    for _ in range(46):
        x, y = rnd.uniform(0, 1600), rnd.uniform(690, 880)
        o.append(f'<path d="M{x:.0f} {y:.0f}h{rnd.uniform(30, 150):.0f}" stroke="#d8ebd6" stroke-width="{1 + (y - 680) / 70:.1f}" stroke-linecap="round" opacity=".5"/>')

    # The bridge: two green steel towers with pointed arches and twin spires.
    deck, T = 560, (800, 1380)
    top = 190
    sag = lambda x: 520 - (520 - top - 26) * ((x - 1090) / 290) ** 2
    main = [(x, sag(x)) for x in range(800, 1381, 20)]
    side = lambda a, b: f"M{a} {top + 26}Q{(a * 2 + b) / 3:.0f} {deck - 120} {b} {deck}"
    hang = "".join(f"M{x} {y:.0f}V{deck}" for x, y in main[1:-1])
    for a, b in ((800, 440), (1380, 1740)):
        for k in range(1, 13):
            t = k / 13
            q = (a * 2 + b) / 3
            x = (1 - t) ** 2 * a + 2 * t * (1 - t) * q + t * t * b
            y = (1 - t) ** 2 * (top + 26) + 2 * t * (1 - t) * (deck - 120) + t * t * deck
            hang += f"M{x:.0f} {y:.0f}V{deck}"
    o.append(f'<path d="{hang}" stroke="#3c7a69" stroke-width="2.5"/>')
    o.append(f'<path d="{curve(main)}{side(800, 440)}{side(1380, 1740)}" fill="none" stroke="#235a4e" stroke-width="9"/>')
    for x in (120, 330, 540):  # approach piers with pointed arches
        o.append(f'<path fill="url(#t)" d="M{x - 40} {deck}h80l12 150h-26v-66q0-36-26-58q-26 22-26 58v66h-26Z"/>')
    o.append(f'<rect y="{deck - 6}" width="1600" height="26" fill="#2a6358"/><rect y="{deck - 6}" width="1600" height="7" fill="#9fcdb2"/>')
    o.append('<path d="' + "".join(f"M{x} {deck + 20}l20 24l20-24" for x in range(0, 1600, 40)) + f'M0 {deck + 44}H1600" fill="none" stroke="#2a6358" stroke-width="5"/>')
    for x in T:
        g = [f'<g transform="translate({x} 0)">']
        legs = "M-64 720L-46 {t}h26L-30 720ZM64 720L46 {t}h-26L30 720Z".format(t=top)
        g.append(f'<path fill="url(#t)" d="{legs}"/>')
        for y, h in ((top, 96), (top + 128, 104), (deck - 96, 90)):  # cross frames cut with pointed arches
            w = 26 + (y - top) * .012
            g.append(f'<path fill="#3a7a69" fill-rule="evenodd" d="M-{w + 14} {y}H{w + 14}V{y + h}H-{w + 14}ZM-{w - 4} {y + h}V{y + h * .62}Q-{w - 6} {y + h * .34} 0 {y + 14}Q{w - 6} {y + h * .34} {w - 4} {y + h * .62}V{y + h}Z"/>')
            g.append(f'<path d="M-{w + 14} {y + 3}H{w + 14}" stroke="#a9d5ba" stroke-width="6"/>')
        for s in (-33, 33):
            g.append(f'<path fill="#2a6358" d="M{s - 13} {top}L{s} {top - 92}L{s + 13} {top}Z"/><path fill="#8cc0a4" d="M{s - 13} {top}L{s} {top - 92}V{top}Z"/>')
        g.append('<path fill="#b9c3ad" d="M-84 700H84l10 70H-94Z"/><path fill="#8d9b8a" d="M20 700H84l10 70H26Z"/></g>')
        o += g
    # gardens along the deck, and vines
    for _ in range(95):
        x = rnd.uniform(0, 1600)
        r = rnd.uniform(9, 25)
        o.append(f'<circle cx="{x:.0f}" cy="{deck - 5 - r * .3:.0f}" r="{r:.0f}" fill="{rnd.choice(["#3d8450", "#5a9c4e", "#2e6f4a", "#83b553"])}"/>')
    for _ in range(9):
        o.append(fir(rnd.uniform(30, 1570), deck, rnd.uniform(50, 90), "#1f5a3f", "#3b7f4f"))
    for _ in range(60):
        x = rnd.choice([rnd.uniform(0, 1600), rnd.choice(T) + rnd.uniform(-50, 50)])
        n = rnd.uniform(40, 130)
        o.append(f'<path d="M{x:.0f} {deck}q{rnd.uniform(-14, 14):.0f} {n / 2:.0f} {rnd.uniform(-8, 8):.0f} {n:.0f}" fill="none" stroke="{rnd.choice(["#3d8450", "#5a9c4e", "#2e6f4a"])}" stroke-width="{rnd.uniform(4, 9):.0f}" stroke-linecap="round"/>')
    for _ in range(26):
        o.append(f'<circle cx="{rnd.uniform(0, 1600):.0f}" cy="{deck - rnd.uniform(4, 20):.0f}" r="5" fill="#e5486b"/>')
    # a small raft with a sail
    o.append('<g transform="translate(590 780)"><path d="M-60 30Q0 44 70 30" stroke="#1a5559" stroke-width="10" fill="none" opacity=".5"/><path fill="#7b4a35" d="M-66 6H72L56 28H-52Z"/><path fill="#a8694a" d="M-66 6H72l-4 7H-62Z"/><path d="M0 6V-98" stroke="#5a3527" stroke-width="6"/><path fill="#fbf3e2" d="M6-94Q64-60 58-10H6Z"/><path fill="#e5486b" d="M6-94Q34-78 47-52H6Z"/></g>')

    # foreground bank: ferns and roses, both corners
    o.append(f'<path fill="{D}" d="M0 900V776Q150 770 270 838T560 900ZM1600 900V740Q1440 752 1330 822T1040 900Z"/>')

    def fern(x, y, a, n):
        g = f'<g transform="translate({x} {y}) rotate({a})"><path d="M0 0Q6-{n / 2:.0f} 0-{n}" stroke="#2f7a4b" stroke-width="5" fill="none"/>'
        for k in range(1, 11):
            yy, l = -n * k / 11, (1 - k / 12) * n * .34
            g += f'<path fill="#3f9058" d="M0 {yy:.0f}q{l * .5:.0f}-{l * .5:.0f} {l:.0f}-{l * .3:.0f}q-{l * .5:.0f} {l * .4:.0f}-{l:.0f} {l * .3:.0f}Z"/><path fill="#5fae62" d="M0 {yy:.0f}q-{l * .5:.0f}-{l * .5:.0f}-{l:.0f}-{l * .3:.0f}q{l * .5:.0f} {l * .4:.0f} {l:.0f} {l * .3:.0f}Z"/>'
        return g + "</g>"
    for x, y in ((40, 800), (170, 815), (300, 868), (1560, 770), (1420, 800), (1290, 862)):
        for a in (-52, -20, 14, 48):
            o.append(fern(x, y, a + rnd.uniform(-8, 8), rnd.uniform(100, 170)))

    def rose(x, y, r):
        return (f'<g transform="translate({x} {y}) scale({r / 40})"><path fill="#4f9a55" d="M-52 14Q-30-8 0 20Q34-6 56 18Q26 44 0 30Q-28 46-52 14Z"/><circle r="38" fill="#b92c50"/>'
                '<path fill="#e5486b" d="M-36-8Q-26-40 6-38Q38-30 36 2Q30 34-2 34Q-34 28-36-8Z"/><path fill="#f27a92" d="M-24-8Q-16-30 8-26Q28-16 22 6Q12 24-8 20Q-26 10-24-8Z"/>'
                '<path fill="#d63a5e" d="M-12-4Q-6-16 8-12Q16-2 8 8Q-6 12-12-4Z"/></g>')
    for x, y, r in ((70, 812, 40), (150, 858, 31), (238, 850, 25), (14, 868, 32), (1530, 790, 44), (1440, 846, 34), (1588, 860, 36), (1350, 868, 24)):
        o.append(rose(x, y, r))
    o.append("</svg>")
    return "".join(o)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "map-old.svg").write_text(map_svg(OLD))
    (OUT / "map-found.svg").write_text(map_svg(FOUND))
    (OUT / "hero.svg").write_text(hero_svg())
