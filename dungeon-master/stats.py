"""Each character's stats and pack. The dungeon master changes them and the program does the sums.

What the stats are called and mean, and what everyone starts with, is in the campaign's
campaign.json. Everything here is known to every player.
"""

import json
import re

from website import character_id

LONGEST_ITEM = 60
LONGEST_NOTE = 160
LONGEST_REASON = 160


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


def apply(state, campaign, characters, absent, stat_changes, pack_changes, number):
    """Make the dungeon master's changes and keep why. Returns a line for each character they touched.

    Characters whose players are away can gain things but never lose them.
    """
    stats = {s["id"]: s for s in campaign.get("stats", [])}
    party_stats = {s["id"]: s for s in campaign.get("shared", [])}
    before = {name: sheet(state, campaign, name) for name in characters}
    after = {name: sheet(state, campaign, name) for name in characters}
    party_before, party_after = shared(state, campaign), shared(state, campaign)
    reasons, pack_reasons = {}, {}

    def because(kept, key, why):
        why = _tidy(why, LONGEST_REASON)
        if why and why not in kept.setdefault(key, []):
            kept[key].append(why)

    for item in stat_changes:
        key, who, change = item["stat"], item["character"], int(item["change"])
        if key in party_stats:
            party_after[key] = _within(party_stats[key], party_after[key] + change)
            because(reasons, ("", key), item["why"])
        elif key in stats and who in after and not (who in absent and change < 0):
            numbers = after[who]["stats"]
            numbers[key] = _within(stats[key], numbers[key] + change)
            because(reasons, (who, key), item["why"])
    for item in pack_changes:
        who, thing = item["character"], _tidy(item["item"], LONGEST_ITEM)
        if who not in after or not thing or (who in absent and not item["carried"]):
            continue
        because(pack_reasons, (who, thing.casefold()), item["why"])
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
                found.append(f"{stat['name']} {old[key]} → {new[key]}{in_brackets(reasons.get((who, key)))}")
        return found

    def in_brackets(why):
        return f" ({'; '.join(why)})" if why else ""

    def latest(who, old, new):
        return {key: {"change": new[key] - old[key], "why": "; ".join(reasons.get((who, key), [])), "round": number}
                for key in new if new[key] != old[key]}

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
            why = {i["name"]: pack_reasons.get((name, i["name"].casefold()), []) for i in old["pack"] + new["pack"]}
            saved["pack"] = new["pack"]
            saved["given"] = [i["name"] for i in _starting_pack(campaign, name)]
        saved.setdefault("last", {}).update(latest(name, old["stats"], new["stats"]))
        had, has = [i["name"] for i in old["pack"]], [i["name"] for i in new["pack"]]
        parts = numbers_changed(name, stats, old["stats"], new["stats"])
        gained, lost = [t for t in has if t not in had], [t for t in had if t not in has]
        changed = [i["name"] for i in new["pack"] if i["name"] in had and i not in old["pack"]]
        if gained or lost or changed:
            saved["last"]["pack"] = {"round": number, "changes": [
                {"name": thing, "change": what, "why": "; ".join(why[thing])}
                for what, things in (("gained", gained), ("lost", lost), ("changed", changed)) for thing in things]}
        parts += [f"now has {thing}{in_brackets(why[thing])}" for thing in gained]
        parts += [f"no longer has {thing}{in_brackets(why[thing])}" for thing in lost]
        if parts:
            lines.append(f"**{name.split()[0]}:** {', '.join(parts)}")
    if party_after != party_before:
        state["shared"].update({k: v for k, v in party_after.items() if v != party_before[k]})
        state["shared_last"].update(latest("", party_before, party_after))
        lines.append(f"**Everyone:** {', '.join(numbers_changed('', party_stats, party_before, party_after))}")
    return lines


def recall(state, campaign, characters, posts):
    """Fill in why the stats last changed, for a game from before that was kept.

    Posts are the program's own messages, oldest first. Each scene is followed by its changes.
    """
    stats = {s["name"]: s["id"] for s in campaign.get("stats", [])}
    party_stats = {s["name"]: s["id"] for s in campaign.get("shared", [])}
    names = {name.split()[0]: name for name in characters}
    number = None
    for text in posts:
        scene = next((r["number"] for r in state["rounds"] if text.strip() and r["scene"].strip().startswith(text.strip())), None)
        number = scene or number
        for line in text.splitlines():
            whose = re.match(r"\*\*(\w+):\*\* ", line)
            if not whose or whose[1] != "Everyone" and whose[1] not in names:
                continue
            for stat, old, new, why in re.findall(r"(?:\*\* |, )([^,()]+?) (\d+) → (\d+)(?: \((.*?)\))?(?=, |$)", line):
                last = {"change": int(new) - int(old), "why": why, **({"round": number} if number else {})}
                if whose[1] == "Everyone" and stat in party_stats:
                    state["shared_last"][party_stats[stat]] = last
                elif whose[1] in names and stat in stats:
                    state["sheets"].setdefault(names[whose[1]], {}).setdefault("last", {})[stats[stat]] = last


def _last(last):
    """Why a stat last changed, for Discord."""
    if not last:
        return ""
    return f"\n-# Last change: {last['change']:+d}" + (f", {last['why']}" if last["why"] else "")


def describe(state, campaign, name):
    """One character's sheet, for Discord."""
    own = sheet(state, campaign, name)
    lines = [f"**{name}**"]
    for stat in campaign.get("stats", []):
        number = own["stats"][stat["id"]]
        last = state["sheets"].get(name, {}).get("last", {}).get(stat["id"])
        lines.append(f"{stat['name']} {_dots(stat, number)}  *{stat['about']}*{_last(last)}")
    lines.append("**Pack**" if own["pack"] else "**Pack:** nothing noted yet")
    lines += [f"- {i['name']}" + (f": {i['note']}" if i["note"] else "") for i in own["pack"]]
    return "\n".join(lines + _party_lines(state, campaign, why=True))


def describe_party(state, campaign, characters):
    """Everyone at a glance, for Discord."""
    lines = []
    for name in characters:
        own = sheet(state, campaign, name)
        numbers = [f"{s['name']} {own['stats'][s['id']]}/{s['max']}" for s in campaign.get("stats", [])]
        things = ", ".join(i["name"] for i in own["pack"]) or "nothing noted yet"
        lines.append(f"**{name.split()[0]}** · " + " · ".join(numbers + [f"Pack: {things}"]))
    return "\n".join(lines + _party_lines(state, campaign))


def _party_lines(state, campaign, why=False):
    numbers = shared(state, campaign)
    lines = [f"**{s['name']}** {_dots(s, numbers[s['id']])}  *{s['about']}*"
             + (_last(state["shared_last"].get(s["id"])) if why else "") for s in campaign.get("shared", [])]
    return ["", *lines] if lines else []


def _dots(stat, number):
    return "●" * number + "○" * (stat["max"] - number) + f" {number}/{stat['max']}"


def view(state, campaign, characters):
    """For the website's play page."""
    party = {}
    for name in characters:
        own = sheet(state, campaign, name)
        party[character_id(name)] = {**own["stats"], "pack": own["pack"],
                                     "last": state["sheets"].get(name, {}).get("last", {})}
    numbers = shared(state, campaign)
    return {
        "stats": [{key: s[key] for key in ("id", "name", "about", "max")} for s in campaign.get("stats", [])],
        "party": party,
        "shared": [{"name": s["name"], "about": s["about"], "value": numbers[s["id"]], "max": s["max"],
                    **({"last": state["shared_last"][s["id"]]} if s["id"] in state["shared_last"] else {})}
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
