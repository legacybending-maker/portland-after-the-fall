"""Each character's stats and pack. The dungeon master changes them and the program does the sums.

What the stats are called and mean, and what everyone starts with, is in the campaign's
campaign.json. Everything here is known to every player.
"""

import json

from website import character_id

LONGEST_ITEM = 60
LONGEST_NOTE = 160


def _tidy(text, longest):
    return " ".join(str(text).split())[:longest]


def sheet(state, campaign, name):
    """One character's sheet. Anything the story hasn't touched is as the campaign starts it."""
    saved = state["sheets"].get(name, {})
    numbers = saved.get("stats", {})
    pack = saved.get("pack", [])
    held = {item["name"].casefold() for item in pack}
    starting = _starting_pack(campaign, name)
    given = saved.get("given")
    if given is None:  # saved before this was kept, when new things had yet to be added at the end
        there = [n for n, i in enumerate(starting, 1) if i["name"].casefold() in held]
        given = [i["name"] for i in starting[:max(there, default=0)]]
    # What the campaign has added since then joins the pack. What the story took away stays gone.
    pack = [i for i in starting if i["name"] not in given and i["name"].casefold() not in held] + pack
    return {
        "stats": {s["id"]: _within(s, numbers.get(s["id"], s["start"])) for s in campaign.get("stats", [])},
        "pack": [dict(item) for item in pack],
    }


def _starting_pack(campaign, name):
    return campaign.get("packs", {}).get(name.split()[0], [])


def shared(state, campaign):
    """The numbers the whole party has in common, as id -> value."""
    return {s["id"]: _within(s, state["shared"].get(s["id"], s["start"])) for s in campaign.get("shared", [])}


def _within(stat, number):
    return max(0, min(stat["max"], number))


def apply(state, campaign, characters, absent, stat_changes, pack_changes):
    """Make the dungeon master's changes. Returns a line for each character they touched.

    Characters whose players are away can gain things but never lose them.
    """
    stats = {s["id"]: s for s in campaign.get("stats", [])}
    party_stats = {s["id"]: s for s in campaign.get("shared", [])}
    before = {name: sheet(state, campaign, name) for name in characters}
    after = {name: sheet(state, campaign, name) for name in characters}
    party_before, party_after = shared(state, campaign), shared(state, campaign)
    reasons = {}
    for item in stat_changes:
        key, who, change = item["stat"], item["character"], int(item["change"])
        if key in party_stats:
            party_after[key] = _within(party_stats[key], party_after[key] + change)
            reasons["", key] = _tidy(item["why"], 80)
        elif key in stats and who in after and not (who in absent and change < 0):
            numbers = after[who]["stats"]
            numbers[key] = _within(stats[key], numbers[key] + change)
            reasons[who, key] = _tidy(item["why"], 80)
    for item in pack_changes:
        who, thing = item["character"], _tidy(item["item"], LONGEST_ITEM)
        if who not in after or not thing or (who in absent and not item["carried"]):
            continue
        pack = after[who]["pack"]
        held = next((i for i in pack if i["name"].casefold() == thing.casefold()), None)
        if not item["carried"]:
            if held:
                pack.remove(held)
        elif held:
            held["note"] = _tidy(item["note"], LONGEST_NOTE)
        else:
            pack.append({"name": thing, "note": _tidy(item["note"], LONGEST_NOTE)})

    def numbers_changed(who, those, old, new):
        found = []
        for key, stat in those.items():
            if old[key] != new[key]:
                why = f" ({reasons[who, key]})" if reasons[who, key] else ""
                found.append(f"{stat['name']} {old[key]} → {new[key]}{why}")
        return found

    lines = []
    for name in characters:
        old, new = before[name], after[name]
        if old == new:
            continue
        # Only what the story has touched is kept, so the rest still follows the campaign's settings.
        saved = state["sheets"].setdefault(name, {})
        saved.setdefault("stats", {}).update(
            {key: value for key, value in new["stats"].items() if value != old["stats"][key]})
        if new["pack"] != old["pack"]:
            saved["pack"] = new["pack"]
            saved["given"] = [i["name"] for i in _starting_pack(campaign, name)]
        had, has = [i["name"] for i in old["pack"]], [i["name"] for i in new["pack"]]
        parts = numbers_changed(name, stats, old["stats"], new["stats"])
        parts += [f"now has {thing}" for thing in has if thing not in had]
        parts += [f"no longer has {thing}" for thing in had if thing not in has]
        if parts:
            lines.append(f"**{name.split()[0]}:** {', '.join(parts)}")
    if party_after != party_before:
        state["shared"].update({k: v for k, v in party_after.items() if v != party_before[k]})
        lines.append(f"**Everyone:** {', '.join(numbers_changed('', party_stats, party_before, party_after))}")
    return lines


def describe(state, campaign, name):
    """One character's sheet, for Discord."""
    own = sheet(state, campaign, name)
    lines = [f"**{name}**"]
    for stat in campaign.get("stats", []):
        number = own["stats"][stat["id"]]
        lines.append(f"{stat['name']} {_dots(stat, number)}  *{stat['about']}*")
    lines.append("**Pack**" if own["pack"] else "**Pack:** nothing noted yet")
    lines += [f"- {i['name']}" + (f": {i['note']}" if i["note"] else "") for i in own["pack"]]
    return "\n".join(lines + _party_lines(state, campaign))


def describe_party(state, campaign, characters):
    """Everyone at a glance, for Discord."""
    lines = []
    for name in characters:
        own = sheet(state, campaign, name)
        numbers = [f"{s['name']} {own['stats'][s['id']]}/{s['max']}" for s in campaign.get("stats", [])]
        things = ", ".join(i["name"] for i in own["pack"]) or "nothing noted yet"
        lines.append(f"**{name.split()[0]}** · " + " · ".join(numbers + [f"Pack: {things}"]))
    return "\n".join(lines + _party_lines(state, campaign))


def _party_lines(state, campaign):
    numbers = shared(state, campaign)
    lines = [f"**{s['name']}** {_dots(s, numbers[s['id']])}  *{s['about']}*" for s in campaign.get("shared", [])]
    return ["", *lines] if lines else []


def _dots(stat, number):
    return "●" * number + "○" * (stat["max"] - number) + f" {number}/{stat['max']}"


def view(state, campaign, characters):
    """For the website's play page."""
    party = {}
    for name in characters:
        own = sheet(state, campaign, name)
        party[character_id(name)] = {**own["stats"], "pack": own["pack"]}
    numbers = shared(state, campaign)
    return {
        "stats": [{key: s[key] for key in ("id", "name", "about", "max")} for s in campaign.get("stats", [])],
        "party": party,
        "shared": [{"name": s["name"], "about": s["about"], "value": numbers[s["id"]], "max": s["max"]}
                   for s in campaign.get("shared", [])],
    }


def for_claude(state, campaign, characters):
    """What the stats mean and where everyone stands."""
    def meaning(stat, whose):
        return f"- `{stat['id']}` ({stat['name']}), 0 to {stat['max']}, {whose}. {stat['guide']}"

    lines = [meaning(s, "one for each character") for s in campaign.get("stats", [])]
    lines += [meaning(s, "shared by the whole party") for s in campaign.get("shared", [])]
    now = {name: sheet(state, campaign, name) for name in characters}
    lines += ["", json.dumps({"characters": now, "shared": shared(state, campaign)}, ensure_ascii=False, indent=1)]
    return "\n".join(lines).strip()
