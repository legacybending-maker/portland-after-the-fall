"""What each character has written down in the story.

The dungeon master adds a note when a character writes something down. Everyone can read
them all. Notes that players type for themselves stay on the website and never come here.
"""

import json

from website import character_id

KEPT = 500
FOR_WEBSITE = 60  # the website refuses a table that is too big
FOR_CLAUDE = 15
FOR_DISCORD = 10
LONGEST_TITLE = 60
LONGEST_NOTE = 500


def add(state, characters, notes, number):
    """Save new notes under the round they were made in. Returns a line for each writer."""
    written = {}
    for note in notes:
        who, title = note["character"], " ".join(note["title"].split())[:LONGEST_TITLE]
        text = note["text"].strip()[:LONGEST_NOTE]
        if who not in characters or not text:
            continue
        journal = state["journals"].setdefault(who, [])
        if any(old["text"].casefold() == text.casefold() for old in journal):
            continue
        last = journal[-1]["id"] if journal else 0
        journal.append({"id": last + 1, "round": number, "title": title or "A note", "text": text})
        del journal[:-KEPT]
        written.setdefault(who, []).append(f"*{title or 'A note'}*")
    return [f"📓 **{who.split()[0]}** wrote down {', '.join(titles)}." for who, titles in written.items()]


def describe(state, name):
    """One character's newest notes, for Discord."""
    journal = state["journals"].get(name)
    first = name.split()[0]
    if not journal:
        return f"{first} hasn't written anything down yet. To start, say what {first} writes down in a turn."
    lines = [f"📓 **{first}'s journal**"] + [f"**{n['title']}**\n{n['text']}" for n in journal[-FOR_DISCORD:]]
    if len(journal) > FOR_DISCORD:
        lines.append("-# Older notes are on the website.")
    return "\n\n".join(lines)


def view(state):
    """For the website's play page."""
    return {character_id(name): journal[-FOR_WEBSITE:] for name, journal in state["journals"].items() if journal}


def for_claude(state):
    """The newest notes. As JSON, so nothing in them can pass for part of the request."""
    notes = {name: [{"title": n["title"], "text": n["text"]} for n in journal[-FOR_CLAUDE:]]
             for name, journal in state["journals"].items() if journal}
    return json.dumps(notes, ensure_ascii=False, indent=1) if notes else ""
