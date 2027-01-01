"""Small maps of where everyone is, posted with each new scene.

The dungeon master says what is where and the program draws it from emoji, so no picture
service is needed. The maps hold only what the players can already see.
"""

import json
import math
import re

from website import character_id

COLUMNS, ROWS = 18, 14
BLOCK = 2  # the ground is given in blocks this many squares wide, then refined
PHONE_COLUMNS = 11  # as many as fit across a phone in Discord
MOST_MAPS = 3
MAPS_REMEMBERED = 8
MOST_THINGS = 8  # of each kind, so the key stays short
MOST_PEOPLE = 16
LONGEST_NAME = 24
MOST_FEET = 1000
CROWD = 4  # this many people within CROWD_COLUMNS by CROWD_ROWS deserve a map of their own
CROWD_COLUMNS, CROWD_ROWS = 6, 5
FINE_ENOUGH = 3  # feet in a square, below which a closer look adds nothing
NEAREST_THINGS = 3  # listed for each character in Discord
BEINGS = ("character", "person")
# In drawing order, so a danger or a way out inside a building stays visible, and people come on top.
KINDS = ("place", "hazard", "exit", "person", "character")

# Letter -> what it is, and how Discord shows it.
GROUND = {
    "g": ("grass", "🟩"),
    "t": ("trees", "🌲"),
    "w": ("water", "🟦"),
    "p": ("pavement or floor", "⬜"),
    "d": ("dirt or wood", "🟫"),
    "s": ("sand or mud", "🟨"),
    "b": ("wall", "🧱"),
    "r": ("rubble", "🪨"),
    "h": ("fire or heat", "🟥"),
    "o": ("dark", "⬛"),
}
USUAL_ICON = {"character": "🙂", "person": "🧑", "place": "🏠", "exit": "🚪", "hazard": "⚠️"}
SPARE_ICONS = ("🔵", "🟣", "🟠", "🔶", "🔷", "⭐", "🔺", "🔻", "💠", "🔴", "🟢", "🟡", "⚪", "💜", "🧡", "💙", "💚", "💛")
# One plain emoji. Joined-up ones and flags come apart on some phones.
ONE_EMOJI = re.compile("[\u2300-\u27bf\u2b00-\u2bff\U0001f300-\U0001f64f\U0001f680-\U0001faff]\ufe0f?")


def _name(text):
    return re.sub(r"[*_`~|<>@#\\]", "", " ".join(str(text).split()))[:LONGEST_NAME].strip()


def _on(number, size):
    return max(0, min(size - 1, int(number)))


def _span(start, length, size):
    return max(1, min(size - start, int(length)))


def _scale(feet):
    return f"One square is about {feet} {'foot' if feet == 1 else 'feet'}" if feet else ""


def _ground(blocks, details):
    """Always the full size, whatever was given."""
    wide, high = COLUMNS // BLOCK, ROWS // BLOCK
    rows = [[c if c in GROUND else "g" for c in str(row).lower()][:wide] or ["g"] for row in blocks[:high]] or [["g"]]
    rows = [row + row[-1:] * (wide - len(row)) for row in rows]
    rows += rows[-1:] * (high - len(rows))
    fine = [[letter for letter in row for _ in range(BLOCK)] for row in rows for _ in range(BLOCK)]
    for patch in details:
        x, y = _on(patch["x"], COLUMNS), _on(patch["y"], ROWS)
        if patch["ground"] in GROUND:
            for row in fine[y:y + _span(y, patch["h"], ROWS)]:
                width = _span(x, patch["w"], COLUMNS)
                row[x:x + width] = [patch["ground"]] * width
    return ["".join(row) for row in fine]


def _free_square(taken, x, y, columns, rows):
    squares = [(column, row) for row in range(rows) for column in range(columns) if (column, row) not in taken]
    return min(squares, key=lambda s: (max(abs(s[0] - x), abs(s[1] - y)), abs(s[0] - x) + abs(s[1] - y)))


def finer(one):
    """A map from before the grid was made finer, at the new size. Everything keeps its place."""
    if one["cols"] * BLOCK != COLUMNS or one["rows"] * BLOCK != ROWS:
        return one
    said = re.search(r"(\d+) (?:feet|foot|ft)", one.get("scale", ""))
    feet = max(1, int(said[1]) // BLOCK) if said else 0
    things = []
    for thing in one["things"]:
        thing = dict(thing, x=thing["x"] * BLOCK, y=thing["y"] * BLOCK)
        if thing["kind"] not in BEINGS:
            thing.update(w=thing["w"] * BLOCK, h=thing["h"] * BLOCK)
        things.append(thing)
    return dict(one, cols=COLUMNS, rows=ROWS, feet=feet, scale=_scale(feet), ground=_ground(one["ground"], []), things=things)


def _carried_over(one, last, known, characters):
    """What the dungeon master left as it was: the ground, the distances and whatever didn't move, apart from the rest."""
    name = _name(one["name"]).casefold()
    here = next((m for m in [*last, *reversed(known)] if m["name"].casefold() == name), None)
    if not one["same_place"] or not here:
        return _ground(one["ground"], one["details"]), max(0, min(MOST_FEET, int(one["feet"]))), [], one["things"]
    # A character may be given by full name, but is kept by first name.
    first_names = {n: n.split()[0] for n in characters}
    touched = [t["name"] for t in one["things"]] + one["gone"]
    touched = {_name(first_names.get(n, n)).casefold() for n in touched}
    still = [t for t in here["things"] if t["name"].casefold() not in touched]
    return here["ground"], here["feet"], still, one["things"]


def _most_that_fit(kind, still, new):
    """As many of a kind as a map takes, and the names of the rest. What the newest scene put there comes first."""
    if kind == "character":
        return [t for t in still + new if t["kind"] == kind], []
    still, new = ([t for t in things if t["kind"] == kind and _name(t["name"])] for things in (still, new))
    most = MOST_PEOPLE if kind == "person" else MOST_THINGS
    room = max(0, most - len(new))
    return still[:room] + new[:most], [_name(t["name"]) for t in still[room:] + new[most:]]


def tidy(given, last, known, characters, icons, log=lambda text: None):
    """The dungeon master's maps, made safe to draw. Each character is on one map at most."""
    maps, placed = [], set()
    # Someone who is named on a map now is there, whatever was carried over to another.
    named = {(n, _name(one["name"])) for one in given[:MOST_MAPS] for t in one["things"] if t["kind"] == "character"
             for n in characters if t["name"] in (n, n.split()[0])}
    for one in given[:MOST_MAPS]:
        ground, feet, still, new = _carried_over(one, last, known, characters)
        things, taken = [], set()
        used = {icon for _, icon in GROUND.values()} | {icons.get(n.split()[0], "") for n in characters}

        def icon_for(kind, wanted):
            choices = [wanted] if ONE_EMOJI.fullmatch(wanted) else []
            icon = next((i for i in (*choices, USUAL_ICON[kind], *SPARE_ICONS) if i not in used), USUAL_ICON[kind])
            used.add(icon)
            return icon

        for kind in reversed(KINDS):
            fitting, left_off = _most_that_fit(kind, still, new)
            if left_off:
                log(f"The map of {_name(one['name']) or 'Here'} was full, so it leaves out {', '.join(left_off)}.")
            for item in fitting:
                x, y = _on(item["x"], COLUMNS), _on(item["y"], ROWS)
                name = _name(item["name"])
                thing = {"kind": kind}
                if kind == "character":
                    full = next((n for n in characters if item["name"] in (n, n.split()[0])), None)
                    elsewhere = {place for n, place in named if n == full} - {_name(one["name"])}
                    if not full or full in placed or elsewhere and (full, _name(one["name"])) not in named:
                        continue
                    placed.add(full)
                    first = full.split()[0]
                    thing.update(who=character_id(full), name=first, icon=icons.get(first) or icon_for(kind, ""))
                else:
                    thing.update(name=name, icon=icon_for(kind, item["icon"].strip()))
                if kind not in BEINGS:
                    thing.update(w=_span(x, item["w"], COLUMNS), h=_span(y, item["h"], ROWS))
                else:
                    x, y = _free_square(taken, x, y, COLUMNS, ROWS)
                    taken.add((x, y))
                things.append({**thing, "x": x, "y": y})
        if things:
            maps.append({"name": _name(one["name"]) or "Here", "cols": COLUMNS, "rows": ROWS,
                         "feet": feet, "scale": _scale(feet), "ground": ground, "things": things})
    return maps


def _squares(thing):
    return [(x, y) for y in range(thing["y"], thing["y"] + thing.get("h", 1))
            for x in range(thing["x"], thing["x"] + thing.get("w", 1))]


def near(one, being):
    """Everyone and everything else on the map, nearest first, in feet. Nothing without a scale."""
    if not one.get("feet"):
        return []
    found = []
    for thing in one["things"]:
        if thing is not being:
            squares = min(math.hypot(x - being["x"], y - being["y"]) for x, y in _squares(thing))
            step = 5 if one["feet"] >= 5 else 1
            found.append({"name": thing["name"], "kind": thing["kind"], "feet": round(squares * one["feet"] / step) * step})
    return sorted(found, key=lambda n: n["feet"])


def remember(known, maps):
    """What stays put in each place, newest last, so it looks the same when the party comes back."""
    lasting = [dict(one, things=[t for t in one["things"] if t["kind"] not in BEINGS]) for one in maps]
    names = {one["name"].casefold() for one in lasting}
    return ([one for one in known if one["name"].casefold() not in names] + lasting)[-MAPS_REMEMBERED:]


def crowded(maps):
    """For the dungeon master: where people stand so close together that a closer look would help."""
    advice = []
    for one in maps:
        beings = [t for t in one["things"] if t["kind"] in BEINGS]
        crowds = [[t for t in beings if 0 <= t["x"] - x < CROWD_COLUMNS and 0 <= t["y"] - y < CROWD_ROWS]
                  for x in range(COLUMNS) for y in range(ROWS)]
        crowd = max(crowds, key=len)
        if one["feet"] > FINE_ENOUGH and len(crowd) >= CROWD:
            feet = max(1, round(one["feet"] * CROWD_COLUMNS / COLUMNS))
            advice.append(f"- {one['name']}: {', '.join(t['name'] for t in crowd)} are close together. If the next scene "
                          f"stays with them there, draw a close-up at about {feet} {'foot' if feet == 1 else 'feet'} a square.")
    return "\n".join(advice)


def _part_for_a_phone(one):
    """The columns to show, as start and end: the ones with every character and the most else. None if too spread out."""
    if one["cols"] <= PHONE_COLUMNS:
        return 0, one["cols"]
    worth = {"character": 1000, "person": 50, "hazard": 10, "exit": 10, "place": 10}
    everyone = sum(t["kind"] == "character" for t in one["things"])
    best = None
    for start in range(one["cols"] - PHONE_COLUMNS + 1):
        seen = [t for t in one["things"] if t["x"] < start + PHONE_COLUMNS and t["x"] + t.get("w", 1) > start]
        middle = -abs(2 * start + PHONE_COLUMNS - one["cols"]) / 100
        score = sum(worth[t["kind"]] for t in seen) + middle
        if sum(t["kind"] == "character" for t in seen) == everyone and (best is None or score > best[0]):
            best = score, start
    return best and (best[1], best[1] + PHONE_COLUMNS)


def _halved(one):
    """The whole map at half the detail. Only for looking at, since people may shift by a square."""
    taken, things = set(), []
    cols, rows = one["cols"] // BLOCK, one["rows"] // BLOCK
    for thing in one["things"]:
        x, y = thing["x"] // BLOCK, thing["y"] // BLOCK
        if thing["kind"] in BEINGS:
            x, y = _free_square(taken, x, y, cols, rows)
            taken.add((x, y))
            things.append(dict(thing, x=x, y=y))
        else:
            right, bottom = (thing["x"] + thing["w"] - 1) // BLOCK, (thing["y"] + thing["h"] - 1) // BLOCK
            things.append(dict(thing, x=x, y=y, w=right - x + 1, h=bottom - y + 1))
    ground = [row[::BLOCK] for row in one["ground"][::BLOCK]]
    feet = one["feet"] * BLOCK
    return dict(one, cols=cols, rows=rows, feet=feet, scale=_scale(feet), ground=ground, things=things)


def draw(one):
    """One map as a Discord message, narrow enough for a phone."""
    part, whole = _part_for_a_phone(one), one
    if not part:
        one = _halved(one)
        part = 0, one["cols"]
    grid = [[GROUND[letter][1] for letter in row] for row in one["ground"]]
    for thing in sorted(one["things"], key=lambda t: KINDS.index(t["kind"])):
        for x, y in _squares(thing):
            grid[y][x] = thing["icon"]
    grid = [row[part[0]:part[1]] for row in grid]
    shown = {square for row in grid for square in row}
    scale = f" · {one['scale'][0].lower()}{one['scale'][1:]}" if one["scale"] else ""
    lines = [f"🗺️ **{one['name']}**{scale}", *("".join(row) for row in grid)]
    standing = {(t["x"], t["y"]): t["name"] for t in one["things"] if t["kind"] in BEINGS}
    for title, kinds in (("", ("character",)), ("", ("person", "place")), ("Ways out: ", ("exit",)), ("Dangers: ", ("hazard",))):
        key = []
        for thing in (t for t in one["things"] if t["kind"] in kinds):
            here = [standing[s] for s in _squares(thing) if s in standing]
            note = ""
            if thing["x"] >= part[1] or thing["x"] + thing.get("w", 1) <= part[0]:
                note = " (off to the east)" if thing["x"] >= part[1] else " (off to the west)"
            elif thing["icon"] not in shown and here:
                note = f" ({' and '.join(here)} there)"
            key.append(f"{thing['icon']} {thing['name']}{note}")
        if key:
            lines.append(title + " · ".join(key))
    lines += _distances(whole)
    small = [f"{icon} {name}" for name, icon in GROUND.values() if icon in shown] + ["north is up"]
    if one is not whole:
        small.append("drawn at half size, because everyone is spread out")
    lines.append("-# " + " · ".join(small))
    return "\n".join(lines)


def _distances(one):
    """A line for each character: how far to the others, and to the things nearest them."""
    lines = []
    for being in (t for t in one["things"] if t["kind"] == "character"):
        others = near(one, being)
        others = [n for n in others if n["kind"] in BEINGS] + [n for n in others if n["kind"] not in BEINGS][:NEAREST_THINGS]
        if others:
            lines.append(f"{being['icon']} " + " · ".join(f"{n['name']} {n['feet'] or 'here'}" for n in others))
    return ["**Distances in feet**", *lines] if lines else []


def who(maps):
    """The players' characters on the maps."""
    return {t["who"] for one in maps for t in one["things"] if t["kind"] == "character"}


def elsewhere(maps, characters):
    """A line for anyone the maps leave out."""
    on = who(maps)
    off = [name.split()[0] for name in characters if character_id(name) not in on]
    return f"Elsewhere: {', '.join(off)}" if maps and off else ""


def key():
    """What the letters mean, for the website."""
    return {letter: {"name": name, "icon": icon} for letter, (name, icon) in GROUND.items()}


def _with_distances(one):
    return dict(one, things=[dict(t, near=near(one, t)) if t["kind"] == "character" and one.get("feet") else t
                             for t in one["things"]])


def for_website(maps):
    return [dict(one, things=[{k: v for k, v in t.items() if k != "name" or t["kind"] != "character"}
                              for t in one["things"]]) for one in map(_with_distances, maps)]


def for_claude(maps):
    return json.dumps([_with_distances(one) for one in maps], ensure_ascii=False) if maps else ""
