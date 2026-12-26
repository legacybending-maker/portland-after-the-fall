"""Saves text files in a GitHub repository, using only Python's standard library."""

import base64
import http.client
import json
import urllib.error
import urllib.request

API = "https://api.github.com"


class GitHubError(Exception):
    """A file could not be read or saved. The message holds no story."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class Repository:
    def __init__(self, key, name, api=API):
        self.key = key
        self.contents = f"{api}/repos/{name}/contents/"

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
            raise GitHubError(f"GitHub answered {error.code}", error.code) from None
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise GitHubError(f"Could not reach GitHub ({type(error).__name__})") from None

    def read(self, path):
        """A file's version and text, from the main branch."""
        found = self.call("GET", path + "?ref=main")
        return found["sha"], base64.b64decode(found["content"]).decode("utf-8")

    def save(self, path, text, message, always=False):
        """Write a file on the main branch, unless it already says the same."""
        version, current = None, None
        try:
            version, current = self.read(path)
        except GitHubError as error:
            if error.status != 404:
                raise
        if text == current and not always:
            return
        body = {
            "message": message,
            "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            "branch": "main",
            "committer": {"name": "Dungeon master", "email": "dungeon-master@example.com"},
        }
        if version:
            body["sha"] = version
        self.call("PUT", path, body)
