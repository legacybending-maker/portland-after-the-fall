"""Turns what the party has just seen into a prompt ready to paste into ChatGPT."""

from website import slug

# The map already has pictures of these.
DRAWN_PLACES = {
    "st-johns", "kaiser-shipyards", "forest-park", "swan-island",
    "industrial-waterfront", "albina", "willamette-river",
}
STYLE = (
    "Match the attached picture's style: detailed ink lines, warm painterly color, mossy greens, "
    "autumn leaves and glowing lanterns. Use it only for style, and don't copy who or what is in it."
)
KINDS = {
    "character": {
        "attach": "the picture of the party walking by the bridge",
        "ask": "Make one illustrated portrait of a character from an overgrown, post-collapse Portland, Oregon.",
        "rules": "- One subject, from the waist up, looking alive and mid-moment\n"
                 "- Upright, three wide by four tall, with a simple background that suits them\n"
                 "- An invented face that doesn't resemble a real person\n"
                 "- No words, letters or borders",
    },
    "place": {
        "attach": "the St. Johns map picture",
        "ask": "Make one small illustration to place on a fantasy map of an overgrown, post-collapse Portland, Oregon.",
        "rules": "- One subject, centered, seen from slightly above, like a miniature on an old illustrated map\n"
                 "- Square PNG, with a real transparent background and clean edges\n"
                 "- A bold, simple silhouette that is still clear when shown very small\n"
                 "- Light from the upper left, and the same scale and line weight as the attached picture\n"
                 "- No people, words, letters, borders or ground shadow",
    },
    "scene": {
        "attach": "the picture of the party walking by the bridge",
        "ask": "Make one wide illustration of a moment in an overgrown, post-collapse Portland, Oregon.",
        "rules": "- Landscape, three wide by two tall, with one clear focus\n- No words, letters or borders",
    },
}


def prompt(kind, name, looks):
    """The whole Discord message. Always short enough for one, so the copy box stays in one piece."""
    parts = KINDS[kind]
    looks = " ".join(looks.replace("`", "'").split())[:600]
    return (
        f"**{name}** ({kind})\nAttach {parts['attach']}, then paste this into ChatGPT:\n"
        f"```\n{parts['ask']} {STYLE}\n\n{parts['rules']}\n\nWhat to draw: {looks}\n```\n"
        f"Save it to the Drive folder as `{kind}-{slug(name)}.png`, then tell Claude it's there."
    )
