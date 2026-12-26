"""Reads what players wrote about their own characters on the campaign website.

It only ever reads. The words belong to the players, so nothing here can change them.
"""

import http.client
import json
import urllib.error
import urllib.request

FIELDS = {
    "from": "where they come from",
    "personality": "personality",
    "love": "what they love",
    "fear": "what they fear",
    "hope": "what they hope for",
}
LONGEST = 2000


class SheetsError(Exception):
    """The players' words could not be read. The message holds none of them."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def read(address, key=""):
    """Character id -> {"words": {...}, "secret": text}.

    "secret" is a private note to the dungeon master. It is None when the website
    didn't share it, which it does only for the right key.
    """
    request = urllib.request.Request(address.rstrip("/") + "/api/sheets")
    request.add_header("User-Agent", "private-family-game")
    if key:
        # Unredirected, so the key can't follow a redirect to another site.
        request.add_unredirected_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            found = json.loads(response.read(1_000_000))["sheets"]
        return {name: _sheet(sheet) for name, sheet in found.items()}
    except urllib.error.HTTPError as error:
        raise SheetsError(f"The website answered {error.code}", error.code) from None
    except (OSError, http.client.HTTPException) as error:
        raise SheetsError(f"Could not reach the website ({type(error).__name__})") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise SheetsError("The website's answer made no sense") from None


def _sheet(sheet):
    words = {field: _text(sheet["words"].get(field)) for field in FIELDS}
    return {
        "words": {field: text for field, text in words.items() if text},
        "secret": _text(sheet["secret"]) if "secret" in sheet else None,
    }


def _text(value):
    return value.strip()[:LONGEST] if isinstance(value, str) else ""
