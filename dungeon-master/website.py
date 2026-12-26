"""Keeps the campaign website up to date, by writing one file in its GitHub repository.

The website is public, so only what the party has already seen goes in the file.
"""

import base64
import http.client
import json
import re
import urllib.error
import urllib.request

API = "https://api.github.com"
WORLD = "website/public/data/world.json"  # kept by hand: the map and the places on it
PROGRESS = "website/public/data/progress.json"  # written only by this program


class WebsiteError(Exception):
    """The website could not be updated. The message holds no story."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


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


class Website:
    def __init__(self, key, repository, api=API):
        self.key = key
        self.contents = f"{api}/repos/{repository}/contents/"

    def call(self, method, path, body=None):
        request = urllib.request.Request(
            self.contents + path, method=method,
            data=None if body is None else json.dumps(body).encode("utf-8"),
        )
        request.add_header("Authorization", "Bearer " + self.key)
        request.add_header("Accept", "application/vnd.github+json")
        request.add_header("User-Agent", "private-family-game")
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            raise WebsiteError(f"GitHub answered {error.code}", error.code) from None
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise WebsiteError(f"Could not reach GitHub ({type(error).__name__})") from None

    def read(self, path):
        """A file's version and text."""
        found = self.call("GET", path + "?ref=main")
        return found["sha"], base64.b64decode(found["content"]).decode("utf-8")

    def publish(self, story, places, always=False):
        """Write the file if it changed. Pushing to main republishes the website."""
        try:
            wanted = progress(story, places, json.loads(self.read(WORLD)[1]))
        except (KeyError, TypeError, ValueError):
            raise WebsiteError("The website's world.json can't be read") from None
        text = json.dumps(wanted, ensure_ascii=False, indent=2) + "\n"
        version, current = None, None
        try:
            version, current = self.read(PROGRESS)
        except WebsiteError as error:
            if error.status != 404:
                raise
        if text == current and not always:
            return
        body = {
            "message": "Update the story on the website",
            "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            "branch": "main",
            "committer": {"name": "Dungeon master", "email": "dungeon-master@example.com"},
        }
        if version:
            body["sha"] = version
        self.call("PUT", PROGRESS, body)
