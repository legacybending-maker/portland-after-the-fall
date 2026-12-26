"""Draws art/hero.svg, the picture at the top of the page.

Run: python3 website/tools/make_art.py
"""
import math, random
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "public" / "art"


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


def fir(x, y, h, dark, light):
    w = h * .27
    body = "M{x:.0f} {t:.0f}l{a:.0f} {b:.0f}h-{c:.0f}l{d:.0f} {e:.0f}H{l:.0f}l{d:.0f} -{e:.0f}h-{c:.0f}Z".format(
        x=x, t=y - h, a=w, b=h * .55, c=w * .4, d=w * .75, e=h * .45, l=x - w * 1.35)
    side = "M{x:.0f} {t:.0f}L{l:.0f} {m:.0f}h{q:.0f}L{ll:.0f} {y:.0f}H{x:.0f}Z".format(
        x=x, t=y - h, l=x - w, m=y - h * .45, q=w * .4, ll=x - w * 1.35, y=y)
    return f'<path fill="{dark}" d="{body}"/><path fill="{light}" d="{side}"/>'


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
    (OUT / "hero.svg").write_text(hero_svg())
