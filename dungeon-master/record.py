"""The lasting record of a campaign, for the dungeon master of a later one.

It holds secrets, so it goes only to the private repository.
"""

KINDS = {
    "choice": "Choices that mattered",
    "character": "How the characters changed",
    "person": "People and creatures met",
    "thread": "Threads opened and closed",
}


def path(campaign, begun):
    return f"records/{campaign}-{begun}.md"


def render(title, state, secret_notes, sheets=""):
    """The whole record as a Markdown document."""
    def bullets(lines):
        return "\n".join(f"- {line}" for line in lines)

    sections = [("The story", "\n\n".join(
        f"### Chapter {e['chapter']}: {e['title']}\n\n{e['text']}" for e in state["story"]))]
    for kind, heading in KINDS.items():
        sections.append((heading, bullets(
            f"{e['text']} (chapter {e['chapter']}, {e['date']})" for e in state["record"] if e["kind"] == kind)))
    sections += [
        ("The party now", bullets(f"**{name}:** {status}" for name, status in state["party"].items())),
        ("Stats and packs", sheets),
        ("Places reached", bullets(f"**{p['name']}:** {p['about']}" for p in state["places"])),
        ("Saved facts", bullets(f"{f['text']} ({f['label']})" for f in state["facts"])),
        ("The dungeon master's private notes", secret_notes),
    ]
    body = "\n\n".join(f"## {heading}\n\n{text}" for heading, text in sections if text.strip())
    return (
        f"# {title}: the record\n\nBegun {state['begun']}. This is for the dungeon master of a later campaign. "
        f"**It gives away secrets, so players shouldn't read it.**\n\n{body}\n"
    )
