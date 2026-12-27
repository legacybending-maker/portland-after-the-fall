"""The whole game in full, to read later or make into a book.

Every scene, action, question and answer, with a file for each chapter. Beside those is
everything ever posted in the story channel, word for word, so nothing is lost. It holds
only what players have seen: no secrets, and no private notes. It does hold their own
words, so it goes only where the owner has chosen.
"""

import json
import re
from datetime import datetime
from pathlib import Path

from discord_api import sent_at

MESSAGES_PER_FILE = 500
PICTURES_AT_ONCE = 3  # so a big folder never keeps the game waiting
CODES = re.compile(r"<[@#][!&]?\d+>")  # Discord's codes for people and channels


def new(begun):
    return {"begun": begun, "rounds": {}, "titles": {}, "told": {}, "messages": {}}


def absorb(book, state, when):
    """Add everything a saved game knows. Later saves know more about the same rounds, so they win."""
    rounds, newest = book["rounds"], state["round"]
    for one in state.get("rounds", []):
        kept = rounds.setdefault(str(one["number"]), {})
        kept["scene"] = one["scene"]
        for part in ("rolls", "answers", "maps"):
            if one.get(part):
                kept[part] = one[part]
        if one.get("turns"):
            kept["turns"] = [turn[:2] for turn in one["turns"]]
    # Saves from before rounds were kept still have the last few scenes, and what led to each.
    for back, old in enumerate(reversed(state.get("scenes", []))):
        number = newest - back
        if number < 1:
            break
        rounds.setdefault(str(number), {}).setdefault("scene", old["scene"])
        if old["actions"] and number > 1:
            rounds.setdefault(str(number - 1), {}).setdefault(
                "turns", [line.split(": ", 1) for line in old["actions"].splitlines() if ": " in line])
    if newest:
        now = rounds.setdefault(str(newest), {})
        # The scene that ends a chapter belongs to it, and the next one opens the new chapter.
        now.setdefault("chapter", _scene_chapter(book, newest, state))
        now["next_chapter"] = state.get("chapter", 0)
        now.setdefault("date", datetime.fromtimestamp(when).strftime("%Y-%m-%d"))
        heard = state.get("background", {})
        # Each absent character's list changes with every scene they miss.
        fresh = {name: events[-1] for name, events in heard.items() if events and events != book["told"].get(name)}
        if fresh:
            now.setdefault("background", fresh)
        book["told"] = {name: list(events) for name, events in heard.items()}
    for entry in state.get("story", []):
        book["titles"][str(entry["chapter"])] = entry["title"]
    for name, journal in state.get("journals", {}).items():
        for note in journal:
            notes = rounds.setdefault(str(note["round"]), {}).setdefault("notes", [])
            if [name, note["title"], note["text"]] not in notes:
                notes.append([name, note["title"], note["text"]])


def _scene_chapter(book, number, state):
    before = book["rounds"].get(str(number - 1), {})
    return before.get("next_chapter", state.get("chapter", 0))


def gather(folder, begun):
    """The story so far, from the copies the game keeps of its earlier rounds."""
    book = new(begun)
    for path in sorted(folder.glob("round-*.json")):
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if state.get("begun") == begun:
            absorb(book, state, path.stat().st_mtime)
    return book


def add_messages(book, messages, since, name_of):
    """Keep what was posted after a message, as it stands now. Earlier ones stay as they are."""
    kept = {n: m for n, m in book["messages"].items() if int(n) <= int(since)}
    for message in messages:
        text = CODES.sub("someone", message["content"]).strip()
        if text:
            kept[message["id"]] = [name_of(message), text]
    book["messages"] = kept


def lost(book):
    """Rounds without a scene, and questions that no saved round has."""
    newest = max(map(int, book["rounds"]), default=0)
    rounds = [n for n in range(1, newest + 1) if not book["rounds"].get(str(n), {}).get("scene")]
    known = {asked[1].strip() for one in book["rounds"].values()
             for answer in one.get("answers", []) for asked in answer["asked"]}
    questions = [(who, text[1:].strip()) for who, text in book["messages"].values()
                 if text.startswith("?") and text.strip("? ") and text[1:].strip() not in known]
    return rounds, questions


def files(book, title, waiting=()):
    """File name -> text. Waiting are the questions that the dungeon master has yet to answer."""
    chapters, chapter = {}, 0
    for number in sorted(book["rounds"], key=int):
        one = book["rounds"][number]
        chapter = one.get("chapter", chapter)
        chapters.setdefault(chapter, {})[number] = one
    made, index = {}, []
    for chapter, rounds in chapters.items():
        name = book["titles"].get(str(chapter))
        heading = f"Chapter {chapter}" + (f": {name}" if name else "")
        written = [_round(number, one) for number, one in rounds.items()]
        made[f"chapter-{chapter:02}.md"] = "\n\n".join([f"# {heading}", *written]) + "\n"
        made[f"data/chapter-{chapter:02}.json"] = json.dumps(rounds, ensure_ascii=False, indent=1) + "\n"
        index.append(f"- [{heading}](chapter-{chapter:02}.md)")
    posted = sorted(book["messages"].items(), key=lambda item: int(item[0]))
    parts = [posted[at:at + MESSAGES_PER_FILE] for at in range(0, len(posted), MESSAGES_PER_FILE)]
    for part, those in enumerate(parts, 1):
        lines = [f"**{who}** · {datetime.fromtimestamp(sent_at(n)):%Y-%m-%d %H:%M}\n\n{text}" for n, (who, text) in those]
        made[f"everything/part-{part:03}.md"] = "\n\n---\n\n".join(lines) + "\n"

    gaps, questions = lost(book)
    notes = []
    if gaps:
        notes.append(f"Round {', '.join(map(str, gaps))} couldn't be recovered here. Look for it under Everything.")
    questions = [f"- {who}: {text}" for who, text in questions if text not in waiting]
    if questions:
        notes.append("These questions aren't in the chapters. Their answers, if there were any, are under Everything:\n\n"
                     + "\n".join(questions))
    made["README.md"] = "\n\n".join([
        f"# {title}: the whole story",
        "Written by the dungeon master program after every round. It holds the family's own words, so keep it private. "
        "It has no plot secrets and no private notes.",
        *index_section("Chapters", index),
        *index_section("Everything", [f"- [Part {n}](everything/part-{n:03}.md)" for n in range(1, len(parts) + 1)],
                       "Every message in the story channel, word for word, with its time."),
        *index_section("What's missing", notes),
    ]) + "\n"
    return made


def write(folder, made):
    """The copy on this computer. As .txt, because Windows opens those with a double click."""
    for name, text in made.items():
        path = folder / name.replace("README.md", "Read me first.txt").replace(".md", ".txt")
        text = text.replace(".md)", ".txt)")
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")


def fetch_art(library, folder):
    """Download pictures that aren't on this computer yet, or have been replaced since. Returns whether more are left."""
    fetched = 0
    for picture in library.listing("art"):
        path = folder / Path(picture["name"]).name
        if path.exists() and path.stat().st_size == picture["size"]:
            continue
        if fetched == PICTURES_AT_ONCE:
            return True
        fetched += 1
        folder.mkdir(parents=True, exist_ok=True)
        path.write_bytes(library.download("art/" + picture["name"]))
    return False


def index_section(heading, lines, about=""):
    if not lines:
        return []
    return [f"## {heading}", *([about] if about else []), "\n".join(lines) if lines[0].startswith("- ") else "\n\n".join(lines)]


def _quoted(who, text):
    """Someone's words as a quote, however many lines they take."""
    return "\n".join("> " + line for line in f"**{who}** {CODES.sub('someone', text).strip()}".splitlines())


def _round(number, one):
    parts = [f"## Round {number}" + (f" · {one['date']}" if one.get("date") else "")]
    parts.append(one["scene"].strip() if one.get("scene") else "*This scene couldn't be recovered here. Look for it under Everything.*")
    parts += [f"*Meanwhile, {name.split()[0]}:* {event}" for name, event in one.get("background", {}).items()]
    parts += [f"*{name.split()[0]} wrote down “{title}”:* {text}" for name, title, text in one.get("notes", [])]
    for answer in one.get("answers", []):
        parts += [_quoted(f"{asked[0].split()[0]} asked:", asked[1]) for asked in answer["asked"]]
        parts.append(f"**The dungeon master answered:** {answer['answer'].strip()}")
    parts += [_quoted(f"{name.split()[0]}:", text) for name, text in one.get("turns", [])]
    if one.get("rolls"):
        parts.append("*Dice: " + ", ".join(f"{name.split()[0]} rolled {roll}" for name, roll in one["rolls"].items()) + "*")
    return "\n\n".join(parts)
