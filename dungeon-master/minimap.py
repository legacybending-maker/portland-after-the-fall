"""Small maps of where everyone is, posted with each new scene.

The dungeon master says what is where and the program draws it from emoji, so no picture
service is needed. The maps hold only what the players can already see.
"""

import json
import re

from website import character_id

COLUMNS, ROWS = 9, 7
MOST_MAPS = 3
MOST_THINGS = 6  # of each kind, so the key stays short
LONGEST_NAME = 24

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
USUAL_ICON = {"character": "🙂", "person": "🧑", "place": "🏠"}
SPARE_ICONS = ("🔵", "🟣", "🟠", "🔶", "🔷", "⭐", "🔺", "🔻", "💠", "🔴", "🟢", "🟡", "⚪", "💜", "🧡", "💙", "💚", "💛")
# One plain emoji. Joined-up ones and flags come apart on some phones.
ONE_EMOJI = re.compile("[\u2300-\u27bf\u2b00-\u2bff\U0001f300-\U0001f64f\U0001f680-\U0001faff]\ufe0f?")


def _name(text):
    return re.sub(r"[*_`~|<>@#\\]", "", " ".join(str(text).split()))[:LONGEST_NAME].strip()


def _on(number, size):
    return max(0, min(size - 1, int(number)))


def _ground(rows):
    """Always the full size, whatever was given."""
    rows = [[c if c in GROUND else "g" for c in str(row).lower()][:COLUMNS] or ["g"] for row in rows[:ROWS]] or [["g"]]
    rows = [row + row[-1:] * (COLUMNS - len(row)) for row in rows]
    return ["".join(row) for row in rows + rows[-1:] * (ROWS - len(rows))]


def _free_square(taken, x, y):
    squares = [(column, row) for row in range(ROWS) for column in range(COLUMNS) if (column, row) not in taken]
    return min(squares, key=lambda s: (max(abs(s[0] - x), abs(s[1] - y)), abs(s[0] - x) + abs(s[1] - y)))


def tidy(given, characters, icons):
    """The dungeon master's maps, made safe to draw. Each character is on one map at most."""
    maps, placed = [], set()
    for one in given[:MOST_MAPS]:
        things, taken = [], set()
        used = {icon for _, icon in GROUND.values()} | {icons.get(n.split()[0], "") for n in characters}

        def icon_for(kind, wanted):
            choices = [wanted] if ONE_EMOJI.fullmatch(wanted) else []
            icon = next((i for i in (*choices, USUAL_ICON[kind], *SPARE_ICONS) if i not in used), USUAL_ICON[kind])
            used.add(icon)
            return icon

        for kind in ("character", "person", "place"):
            for item in [i for i in one["things"] if i["kind"] == kind]:
                x, y = _on(item["x"], COLUMNS), _on(item["y"], ROWS)
                name = _name(item["name"])
                thing = {"kind": kind}
                if kind == "character":
                    full = next((n for n in characters if item["name"] in (n, n.split()[0])), None)
                    if not full or full in placed:
                        continue
                    placed.add(full)
                    first = full.split()[0]
                    thing.update(who=character_id(full), name=first, icon=icons.get(first) or icon_for(kind, ""))
                elif not name or sum(t["kind"] == kind for t in things) >= MOST_THINGS:
                    continue
                else:
                    thing.update(name=name, icon=icon_for(kind, item["icon"].strip()))
                if kind == "place":
                    thing.update(w=max(1, min(COLUMNS - x, int(item["w"]))), h=max(1, min(ROWS - y, int(item["h"]))))
                else:
                    x, y = _free_square(taken, x, y)
                    taken.add((x, y))
                things.append({**thing, "x": x, "y": y})
        if things:
            maps.append({"name": _name(one["name"]) or "Here", "cols": COLUMNS, "rows": ROWS,
                         "ground": _ground(one["ground"]), "things": things})
    return maps


def draw(one):
    """One map as a Discord message."""
    grid = [[GROUND[letter][1] for letter in row] for row in one["ground"]]
    # Places first, so whoever stands in one shows on top of it.
    for thing in sorted(one["things"], key=lambda t: t["kind"] != "place"):
        for y in range(thing["y"], thing["y"] + thing.get("h", 1)):
            for x in range(thing["x"], thing["x"] + thing.get("w", 1)):
                grid[y][x] = thing["icon"]
    shown = {square for row in grid for square in row}
    lines = [f"🗺️ **{one['name']}**", *("".join(row) for row in grid)]
    for kinds in (("character",), ("person", "place")):
        key = [f"{t['icon']} {t['name']}" for t in one["things"] if t["kind"] in kinds and t["icon"] in shown]
        if key:
            lines.append(" · ".join(key))
    lines.append("-# " + " · ".join(f"{icon} {name}" for name, icon in GROUND.values() if icon in shown) + " · north is up")
    return "\n".join(lines)


def elsewhere(maps, characters):
    """A line for anyone the maps leave out."""
    on = {t["who"] for one in maps for t in one["things"] if t["kind"] == "character"}
    off = [name.split()[0] for name in characters if character_id(name) not in on]
    return f"Elsewhere: {', '.join(off)}" if maps and off else ""


def key():
    """What the letters mean, for the website."""
    return {letter: {"name": name, "icon": icon} for letter, (name, icon) in GROUND.items()}


def for_website(maps):
    return [dict(one, things=[{k: v for k, v in t.items() if k != "name" or t["kind"] != "character"}
                              for t in one["things"]]) for one in maps]


def for_claude(maps):
    return json.dumps(maps, ensure_ascii=False) if maps else ""
