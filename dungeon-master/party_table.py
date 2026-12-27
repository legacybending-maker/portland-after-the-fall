"""Links the website's party table with the table talk channel in Discord.

Players chat there, and share notes with the whole party. None of it is ever a turn, and
the dungeon master never sees it. Each side sends its newest messages as they stand now,
so edits and deletions carry over too.
"""

import hashlib
import re

import talk
from discord_api import DiscordError, sent_at
from sheets import SheetsError
from website import character_id

KINDS = ("chat", "notes")
WEBSITE_SENDS = 100  # of each kind. With fewer, the website has sent all there are.
FROM_DISCORD = 50
LONGEST = 1000
LONGEST_POST = 1900  # Discord allows 2000 characters
TOO_OLD = 3 * 86400  # so linking the two for the first time doesn't repeat old talk
MOST_DELETED = 5  # at once. More looks like trouble at the website, not a player tidying up.
KEPT = 500
RETRY_SECONDS = 300
CHANNEL_RETRY_SECONDS = 3600


def read(address, key):
    """What is on the website's party table now, oldest first."""
    found = talk.fetch(address, "/api/chat", key)
    try:
        return {kind: [{"id": int(e["id"]), "who": str(e["who"]), "text": str(e["text"]).strip(), "at": int(e["at"])}
                       for e in found[kind]] for kind in KINDS}
    except (ValueError, KeyError, TypeError):
        raise SheetsError("The website's answer made no sense") from None


class PartyTable:
    def __init__(self, game, read_party):
        self.game = game
        self.read_party = read_party
        self.channel = None
        self.find_after = 0
        self.read_after = 0
        self.trouble = None
        self.said = None  # what players have typed in Discord, once it has been read

    def update(self):
        """Carry messages both ways. A problem never holds up the game."""
        game = self.game
        address, key = game.campaign.get("website"), game.config["sheets_key"]
        if not address or not key:
            return
        try:
            if not self.find_channel():
                return
            self.from_discord()
            if game.now() >= self.read_after:
                self.from_website(address, key)
        except DiscordError as error:
            if error.status in (403, 404):  # the channel was deleted or closed to the program
                self.channel, self.said = None, None
                self.find_after = game.now() + CHANNEL_RETRY_SECONDS

    def find_channel(self):
        game = self.game
        if not self.channel and game.now() >= self.find_after:
            self.channel = game.discord.sibling(game.channel, game.campaign["channels"]["table_talk"])
            if not self.channel:
                self.find_after = game.now() + CHANNEL_RETRY_SECONDS
        return self.channel

    # From Discord to the website

    def from_discord(self):
        """The newest messages from players. The program's own posts are left out."""
        game, players = self.game, self.game.state["players"]
        said = []
        for message in game.discord.recent(self.channel, FROM_DISCORD):
            player = players.get(message["author"]["id"])
            text = self.plain(message)[:LONGEST]
            if player and text and game.is_ordinary(message):
                said.append({"id": message["id"], "who": character_id(player["character"]), "text": text,
                             "at": int(sent_at(message["id"]))})
        self.said = said

    def plain(self, message):
        """A message's text, with Discord's codes for people and emoji turned into words."""
        def person(code):
            player = self.game.state["players"].get(code[1])
            return "@" + (player["character"].split()[0] if player else "someone")

        text = re.sub(r"<@!?(\d+)>", person, message["content"])
        return re.sub(r"<a?(:\w+:)\d+>", r"\1", text).strip()

    def view(self):
        """For the website, once the two are linked."""
        return {} if self.said is None else {"chat": self.said}

    # From the website to Discord

    def from_website(self, address, key):
        game = self.game
        try:
            table = self.read_party(address, key)
        except SheetsError as error:
            self.read_after = game.now() + RETRY_SECONDS
            # 404 only means that the website doesn't have this yet.
            if error.status != 404 and str(error) != self.trouble:
                game.log(f"The website's party table wasn't read: {error}. The game carries on.")
            self.trouble = str(error)
            return
        self.trouble = None
        for kind in KINDS:
            self.carry(kind, table[kind])

    def carry(self, kind, entries):
        """Make Discord match the website. What's kept is each entry's Discord message and a mark of its text."""
        game = self.game
        known = game.state["party_table"].setdefault(kind, {})
        for entry in entries:
            number, name = str(entry["id"]), next((n for n in game.characters if character_id(n) == entry["who"]), None)
            if not name or not entry["text"]:
                continue
            mark = hashlib.sha256(entry["text"].encode("utf-8")).hexdigest()[:16]
            posted, last = known.get(number, ("", None))
            if last == mark:
                continue
            text = self.wording(kind, name, entry["text"])
            if last is None:
                if game.now() - entry["at"] < TOO_OLD:
                    posted = game.discord.post(self.channel, text, f"{kind}-{number}")["id"]
            elif posted:
                self.gently(game.discord.edit, posted, text)
            known[number] = (posted, mark)
            game.save()

        here = {str(entry["id"]) for entry in entries}
        oldest = min((entry["id"] for entry in entries), default=0) if len(entries) >= WEBSITE_SENDS else 0
        gone = [number for number in known if number not in here and int(number) >= oldest]
        for number in gone:
            posted, _ = known[number]
            if posted and len(gone) <= MOST_DELETED:
                self.gently(game.discord.delete, posted)
            del known[number]
            game.save()
        for number in sorted(known, key=int)[:-KEPT]:
            del known[number]

    def wording(self, kind, name, text):
        first = name.split()[0]
        text = f"📌 **{first}** shared a note:\n{text}" if kind == "notes" else f"**{first}:** {text}"
        return text if len(text) <= LONGEST_POST else text[:LONGEST_POST].rstrip() + "…"

    def gently(self, change, posted, *rest):
        """Change one of the program's posts, unless someone has already deleted it."""
        try:
            change(self.channel, posted, *rest)
        except DiscordError as error:
            if error.status != 404:
                raise
