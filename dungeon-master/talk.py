"""Players' reactions and replies to each other, shared between Discord and the website.

This is table talk. It is never a turn, and the dungeon master never sees it.
"""

import http.client
import json
import urllib.error
import urllib.request

from discord_api import DiscordError
from sheets import SheetsError
from website import character_id

MARK = "💬"  # put on a Discord reply, so nobody thinks it was their turn
LATE = "⌛"  # put on a turn that was edited after its scene was written
OUR_MARKS = (MARK, LATE, "\N{GAME DIE}")
LONGEST_REPLY = 500
LONGEST_EMOJI = 16
RETRY_SECONDS = 300


def read(address, key, after):
    """What was said on the website since the numbered entry, oldest first."""
    try:
        found = fetch(address, f"/api/talk?after={int(after)}", key)["talk"]
        return sorted((e for e in found if isinstance(e["n"], int)), key=lambda e: e["n"])
    except (KeyError, TypeError):
        raise SheetsError("The website's answer made no sense") from None


def fetch(address, path, key):
    """Get something that the website shares only with the program."""
    request = urllib.request.Request(address.rstrip("/") + path)
    request.add_header("User-Agent", "private-family-game")
    # Unredirected, so the key can't follow a redirect to another site.
    request.add_unredirected_header("Authorization", "Bearer " + key)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.loads(response.read(1_000_000))
    except urllib.error.HTTPError as error:
        raise SheetsError(f"The website answered {error.code}", error.code) from None
    except (OSError, http.client.HTTPException) as error:
        raise SheetsError(f"Could not reach the website ({type(error).__name__})") from None
    except ValueError:
        raise SheetsError("The website's answer made no sense") from None


class Talk:
    def __init__(self, game, read_talk):
        self.game = game
        self.read_talk = read_talk
        self.counts = {}  # (message, emoji) -> how many there were when we last asked who
        self.read_after = 0
        self.trouble = None

    # Discord replies

    def about(self, message):
        """The turn or question that a message is chat about, or None if it isn't chat."""
        filed = self.game.state["chat"]
        if message["id"] in filed:
            return filed[message["id"]]
        if int(message["id"]) <= int(self.game.state["cursor"] or 0):
            return None  # dealt with already, as a turn
        return self._find(message)

    def _find(self, message):
        filed, players = self.game.state["chat"], self.game.state["players"]
        above = message.get("referenced_message")
        if not above or self.game.sender(message) not in players or message["content"].strip().startswith(("!", "?")):
            return None
        if above["id"] in filed:
            return filed[above["id"]]
        who = self.game.sender(above)
        # A reply to the dungeon master or to oneself is how some people take their turn.
        return above["id"] if who in players and who != self.game.sender(message) else None

    def file(self, message):
        """Remember a Discord reply as chat. Returns whether it was."""
        about = self._find(message)
        if not about:
            return False
        self.game.state["chat"][message["id"]] = about
        self.game.tick_message(message, MARK)
        return True

    # Sharing

    def update(self):
        """Swap reactions and replies with the website. A problem never holds up the game."""
        game = self.game
        address, key = game.campaign.get("website"), game.config["sheets_key"]
        if not address or not key or not game.state["started"]:
            return
        try:
            self.from_discord()
            if game.now() >= self.read_after:
                self.from_website(address, key)
        except DiscordError:
            pass  # the next look at Discord tries again

    def from_discord(self):
        """Collect Discord's reactions and replies from this round and the one before."""
        game, state = self.game, self.game.state
        since = int(state["chat_since"] or state["round_start"])
        found = {m["id"]: m for m in game.messages_after(str(since))}
        shown = self.shown()
        self.mark_late_edits(found)
        talk = {}
        for target in shown:
            old = state["talk"].get(target, {"reactions": [], "replies": []})
            reactions = self.reactions(found[target], old["reactions"]) if target in found else old["reactions"]
            # Anything in reach is read afresh, so edits and deletions count.
            replies = [r for r in old["replies"] if int(r["id"]) <= since]
            for number, message in found.items():
                text = message["content"].strip()[:LONGEST_REPLY]
                if state["chat"].get(number) == target and text:
                    who = state["players"].get(game.sender(message))
                    if who:
                        replies.append({"id": number, "who": who["character"], "text": text})
            if reactions or replies:
                talk[target] = {"reactions": reactions, "replies": replies}
        state["talk"] = talk
        state["site_reactions"] = {n: chosen for n, chosen in state["site_reactions"].items() if n in shown}
        state["chat"] = {n: about for n, about in state["chat"].items() if about in shown or int(n) > since}

    def mark_late_edits(self, found):
        """The scene keeps the words it was written from, so say so when they change afterwards."""
        state = self.game.state
        used = {turn[2]: turn[1] for r in state["rounds"][:-1] for turn in r["turns"] if len(turn) > 2}
        state["late_edits"] = [n for n in state["late_edits"] if n in used]
        for number, text in used.items():
            if number in found and number not in state["late_edits"] and found[number]["content"].strip() != text:
                state["late_edits"].append(number)
                self.game.save()
                self.game.tick_message(found[number], LATE)

    def reactions(self, message, old):
        known = {r["emoji"]: r["who"] for r in old}
        found = []
        for reaction in message.get("reactions", []):
            emoji, count = reaction["emoji"].get("name"), reaction["count"]
            if reaction["emoji"].get("id") or not emoji or emoji in OUR_MARKS or count <= reaction.get("me", False):
                continue
            if self.counts.get((message["id"], emoji)) == count:
                who = known.get(emoji, [])
            else:
                players = self.game.state["players"]
                who = [players[user]["character"]
                       for user in self.game.discord.reactors(self.game.channel, message["id"], emoji) if user in players]
                self.counts[message["id"], emoji] = count
            if who:
                found.append({"emoji": emoji, "who": who})
        return found

    def from_website(self, address, key):
        game, state = self.game, self.game.state
        try:
            entries = self.read_talk(address, key, state["talk_seen"])
        except SheetsError as error:
            self.read_after = game.now() + RETRY_SECONDS
            # 404 only means that the website doesn't have this yet.
            if error.status != 404 and str(error) != self.trouble:
                game.log(f"Reactions and replies from the website weren't read: {error}. The game carries on.")
            self.trouble = str(error)
            return
        self.trouble = None
        for entry in entries:
            if entry["n"] <= state["talk_seen"]:
                continue
            try:
                self.pass_on(entry)
            except DiscordError as error:
                if error.status not in (400, 403, 404):
                    raise
                # The message is gone, or Discord doesn't know the emoji.
            state["talk_seen"] = entry["n"]
            game.save()

    def pass_on(self, entry):
        """Show one thing from the website in Discord."""
        game, state = self.game, self.game.state
        name = next((n for n in game.characters if character_id(n) == entry.get("who")), None)
        target, emoji, text = (str(entry.get(part) or "").strip() for part in ("to", "emoji", "text"))
        if not name or not (target.isascii() and target.isdigit()):
            return
        if text and not entry.get("gone"):
            text = f"{MARK} **{name.split()[0]}:** {text[:LONGEST_REPLY]}"
            posted = game.discord.post(game.channel, text, f"talk-{entry['n']}", reply_to=target)
            state["chat"][posted["id"]] = target
        elif emoji and len(emoji) <= LONGEST_EMOJI and emoji not in OUR_MARKS:
            # The program can add each emoji once, however many people on the website chose it.
            choices = state["site_reactions"].setdefault(target, {})
            chosen = set(choices.get(emoji, []))
            if entry.get("gone"):
                if chosen == {name}:
                    game.discord.unreact(game.channel, target, emoji)
                chosen.discard(name)
            else:
                game.discord.react(game.channel, target, emoji)
                chosen.add(name)
            choices[emoji] = sorted(chosen)

    # For the play page

    def shown(self):
        """The ids of every turn and question on the play page."""
        turns = [turn for r in self.game.state["rounds"] for turn in r["turns"]] + self.game.open_turns
        turns += [asked for r in self.game.state["rounds"] for answer in r["answers"] for asked in answer["asked"]]
        return {turn[2] for turn in turns if len(turn) > 2} | {q["id"] for q in self.game.state["questions"] if "id" in q}

    def view(self):
        return {target: {
            "reactions": [{"emoji": r["emoji"], "who": [character_id(n) for n in r["who"]]} for r in about["reactions"]],
            "replies": [{"who": character_id(r["who"]), "text": r["text"]} for r in about["replies"]],
        } for target, about in self.game.state["talk"].items()}
