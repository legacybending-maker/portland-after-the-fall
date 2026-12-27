"""The few Discord calls the game needs, using only Python's standard library."""

import http.client
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://discord.com/api/v10"
MESSAGE_LIMIT = 1900  # Discord allows 2000 characters
# View channel, send messages, read history, add reactions, and make the game's channels.
PERMISSIONS = 1024 | 2048 | 65536 | 64 | 16
MESSAGE_CONTENT_FLAGS = (1 << 18) | (1 << 19)


class DiscordError(Exception):
    """Discord refused a request or could not be reached."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class Discord:
    def __init__(self, token, api=API):
        self.token = token
        self.api = api

    def call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode("utf-8")
        request = urllib.request.Request(self.api + path, data=data, method=method)
        request.add_header("Authorization", "Bot " + self.token)
        request.add_header("User-Agent", "DiscordBot (private-family-game, 1.0)")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        for _ in range(5):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    raw = response.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as error:
                if error.code != 429:
                    raise DiscordError(f"Discord answered {error.code}", error.code) from None
                try:
                    wait = float(json.loads(error.read()).get("retry_after", 5))
                except (ValueError, AttributeError):
                    wait = 5.0
                time.sleep(min(wait, 60) + 0.1)
            except (OSError, ValueError, http.client.HTTPException) as error:
                raise DiscordError(f"Could not reach Discord ({type(error).__name__})") from None
        raise DiscordError("Discord asked the program to slow down", 429)

    def can_read_messages(self):
        """Whether the bot's Message Content switch is on."""
        app = self.call("GET", "/applications/@me")
        return bool((app.get("flags") or 0) & MESSAGE_CONTENT_FLAGS)

    def latest_message_id(self, channel):
        found = self.call("GET", f"/channels/{channel}/messages?limit=1")
        return found[0]["id"] if found else "0"

    def messages_after(self, channel, message_id):
        """Every message after the given one, oldest first."""
        messages = []
        while True:
            query = urllib.parse.urlencode({"after": message_id, "limit": 100})
            page = self.call("GET", f"/channels/{channel}/messages?{query}")
            page.sort(key=lambda message: int(message["id"]))
            messages += page
            if len(page) < 100:
                return messages
            message_id = page[-1]["id"]

    def post(self, channel, text, nonce=None, reply_to=None):
        body = {"content": text, "allowed_mentions": {"parse": []}}
        if reply_to:
            body["message_reference"] = {"message_id": reply_to, "fail_if_not_exists": False}
        if nonce:
            # Discord drops a repeat with the same nonce, so a retry can't double-post.
            body.update(nonce=nonce, enforce_nonce=True)
        return self.call("POST", f"/channels/{channel}/messages", body)

    def recent(self, channel, count):
        """The newest messages, oldest first."""
        return self.call("GET", f"/channels/{channel}/messages?limit={count}")[::-1]

    def edit(self, channel, message_id, text):
        self.call("PATCH", f"/channels/{channel}/messages/{message_id}",
                  {"content": text, "allowed_mentions": {"parse": []}})

    def delete(self, channel, message_id):
        self.call("DELETE", f"/channels/{channel}/messages/{message_id}")

    def sibling(self, channel, name):
        """The id of the text channel with this name on the same server, or None."""
        server = self.call("GET", f"/channels/{channel}")["guild_id"]
        return next((c["id"] for c in self.call("GET", f"/guilds/{server}/channels")
                     if c["type"] == 0 and c["name"] == name), None)

    def react(self, channel, message_id, emoji):
        self.call("PUT", self._reactions(channel, message_id, emoji) + "/@me")

    def unreact(self, channel, message_id, emoji):
        """Take back the program's own reaction."""
        self.call("DELETE", self._reactions(channel, message_id, emoji) + "/@me")

    def reactors(self, channel, message_id, emoji):
        """The ids of the people who reacted with one emoji."""
        return [user["id"] for user in self.call("GET", self._reactions(channel, message_id, emoji) + "?limit=100")]

    def _reactions(self, channel, message_id, emoji):
        return f"/channels/{channel}/messages/{message_id}/reactions/{urllib.parse.quote(emoji, safe='')}"


def sent_at(message_id):
    """When a message was sent, in seconds. Discord builds the time into the id."""
    return ((int(message_id) >> 22) + 1420070400000) / 1000


def changed_at(message):
    """When a message was last edited, or sent if it never was, in seconds."""
    edited = message.get("edited_timestamp")
    return max(sent_at(message["id"]), datetime.fromisoformat(edited).timestamp() if edited else 0)


def split_text(text, limit=MESSAGE_LIMIT):
    """Cut a long scene into messages, between paragraphs or sentences if possible."""
    parts = []
    text = text.strip()
    while len(text) > limit:
        for separator in ("\n\n", "\n", ". ", " "):
            cut = text.rfind(separator, limit // 3, limit)
            if cut > 0:
                cut += len(separator.rstrip())
                break
        else:
            cut = limit
        parts.append(text[:cut].strip())
        text = text[cut:].strip()
    return parts + [text] if text else parts
