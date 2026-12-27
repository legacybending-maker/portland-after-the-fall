"""Turns what the party has just seen into a prompt ready to paste into ChatGPT."""

import re

from website import slug

KINDS = {
    "character": {
        "ask": "Make one illustrated portrait of a character from {setting}.",
        "rules": "- One subject, from the waist up, looking alive and mid-moment\n"
                 "- Upright, three wide by four tall, with a simple background that suits them\n"
                 "- An invented face that doesn't resemble a real person\n"
                 "- No words, letters or borders",
    },
    "place": {
        "ask": "Make one small illustration to place on a fantasy map of {setting}.",
        "rules": "- One subject, centered, seen from slightly above, like a miniature on an old illustrated map\n"
                 "- Square PNG, with a real transparent background and clean edges\n"
                 "- A bold, simple silhouette that is still clear when shown very small\n"
                 "- Light from the upper left, and the same scale and line weight as the map in the attached sheet\n"
                 "- No people, words, letters, borders or ground shadow",
    },
    "scene": {
        "ask": "Make one wide illustration of a moment in {setting}.",
        "rules": "- Landscape, three wide by two tall, with one clear focus\n- No words, letters or borders",
    },
}


def named(names, text):
    return any(re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE) for name in names)


def prompt(kind, name, looks, look_and_feel, party=()):
    """The whole Discord message. Always short enough for one, so the copy box stays in one piece."""
    parts = KINDS[kind]
    ask = parts["ask"].format(setting=look_and_feel["setting"])
    looks = " ".join(looks.replace("`", "'").split())[:600]
    heroes = kind == "scene" and named(party, looks)
    companions = kind == "scene" and named(look_and_feel["companions"], looks)
    people = kind == "scene" and named(look_and_feel.get("story_people", []), looks)
    sheets = [look_and_feel["party_sheet"]] if heroes else []
    if people:
        sheets.append(look_and_feel["story_people_sheet"])
    if companions or not sheets:
        sheets.append(look_and_feel["companion_sheet"])
    style = f"Match the attached style: {look_and_feel['style']}. "
    if heroes or companions or people:
        style += ("Match the face, hair, clothing and gear of each character named below, unless I describe them "
                  f"differently. {look_and_feel['party_note']} Draw only the characters I name, and copy no panels.")
    else:
        style += "Use it only for style, and don't copy who or what is in it."
    return (
        f"**{name}** ({kind})\nAttach {' and '.join(f'`{sheet}`' for sheet in sheets)}, then paste this into ChatGPT:\n"
        f"```\n{ask} {style}\n\n{parts['rules']}\n\nWhat to draw: {looks}\n```\n"
        f"Save it to the Drive folder as `{kind}-{slug(name)}.png`, then tell Claude it's there."
    )
