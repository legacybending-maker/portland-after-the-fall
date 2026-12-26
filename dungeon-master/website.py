"""Keeps the campaign website up to date, by writing one file in its GitHub repository.

The website is public, so only what the party has already seen goes in the file.
"""

import json
import re

from github import GitHubError

WORLD = "website/public/data/world.json"  # kept by hand: the map and the places on it
PROGRESS = "website/public/data/progress.json"  # written only by this program


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


def progress(story, places, world):
    """The file's contents. Places already on the map are named by id, and new ones described."""
    known = {slug(place["name"]): place["id"] for place in world["places"]}
    bounds = world["bounds"]
    visited, found = [], []
    for place in places:
        name = slug(place["name"])
        if name in known:
            visited.append(known[name])
        elif (
            name
            and bounds["south"] <= place["lat"] <= bounds["north"]
            and bounds["west"] <= place["lon"] <= bounds["east"]
        ):
            found.append({"id": name, **{key: place[key] for key in ("name", "about", "lat", "lon")}})
    return {
        "story": [{"title": entry["title"], "text": entry["text"]} for entry in story],
        "visited": visited,
        "places": found,
    }


def publish(repository, story, places, always=False):
    """Write the file if it changed. Pushing to main republishes the website."""
    try:
        wanted = progress(story, places, json.loads(repository.read(WORLD)[1]))
    except (KeyError, TypeError, ValueError):
        raise GitHubError("The website's world.json can't be read") from None
    text = json.dumps(wanted, ensure_ascii=False, indent=2) + "\n"
    repository.save(PROGRESS, text, "Update the story on the website", always)
