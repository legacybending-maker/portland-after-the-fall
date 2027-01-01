"""The round: who has acted, when it closes, and what the game remembers."""

import base64
import hashlib
import json
import os
import random
import re
import secrets
import time
import zlib
from datetime import datetime, timedelta
from pathlib import Path

import art
import book
import claude_dm
import journal
import minimap
import party_table
import record
import sheets
import stats
import table
import talk
import website
from claude_dm import ClaudeError
from discord_api import DiscordError, changed_at, sent_at, split_text
from github import GitHubError
from sheets import SheetsError
from website import slug

TICK = "\N{GAME DIE}"
# What the website's dice button posts. Trusted only from a webhook, since anyone can type it.
WEBSITE_ROLL = re.compile(TICK + r" rolled \*\*(\d{1,2})\*\* on a d20")
# What the website posts when someone takes their seat there.
WEBSITE_JOIN = "\N{WAVING HAND SIGN} joined the game"
# A website player's own choices. Nothing here can take another character's seat.
MAP_AGAIN = ("closer", "redraw")  # after !map
NO_MAP = "There's no map yet. The next scene brings one."
WEBSITE_COMMANDS = ("!start", "!go", "!skip", "!away", "!wait", "!around")
ORDINARY_MESSAGE_TYPES = (0, 19)  # a new message, or a reply
MISSES_BEFORE_NOT_WAITING = 2
ONLY_ROLLED_SECONDS = 600  # time to add words after a roll
RECENT_SCENES = 6
WEBSITE = "web:"  # starts the player key of someone who has only used the website
RETRY_MINUTES = (5, 15, 30, 60)
# Waiting won't fix these. Someone has to sign in to Claude again or repair the install.
NEEDS_A_PERSON = re.compile(r"logged in|/login|authenticat|oauth|Run Setup", re.IGNORECASE)
SAVES_KEPT = 30
LIMIT_TOLD_EVERY = 12 * 3600
PICTURES_PER_ROUND = 2
SHEETS_EVERY_SECONDS = 300
SHEETS_SETTLE_SECONDS = 300  # lets a player finish writing before a portrait is made
LONGEST_PORTRAIT = 2000
TABLE_EVERY_SECONDS = 600  # tells the website that this computer is on
TABLE_RETRY_SECONDS = 60
BOOK_EVERY_SECONDS = 3600  # besides after each scene and answer
ART_EVERY_SECONDS = 6 * 3600

HELP = """**How to play**
Say what your character does, in plain words. That's it. You can add to it or edit it until the round closes. A ⌛ means an edit came after the scene was written, so mention it in your next turn.
Start a message with `?` for a quick question that doesn't use your turn, or with `(` for table talk the dungeon master ignores.

**Dice**
If the dungeon master asks you to roll, type `!roll` or use the button on the website. If you don't, it's rolled for you. You can add what your character does, but the roll alone counts as your turn.

**Joining and skipping**
`!play Name` takes a character
`!skip` sits this round out, and `!skip Name` moves on without someone this round
`!away` stops rounds waiting for you until you next post
`!around` always plays around you, and `!wait` makes rounds wait for you again
Your character is safe whenever you're not here, and does something fitting in the background.

**Chatting**
Reply or react to another player's message and it's just between the players. It gets a 💬 and doesn't use your turn. To act, write a new message.

**Your character**
`!sheet` your stats and what you carry, `!sheet Name` someone else's, `!party` everyone's
The dungeon master keeps these up to date, so there's nothing to write down.
`!notes` what your character has written down in the story. To add something, write it in a turn, like "I note down the ferry times"

**Anytime**
`!map` where everyone is, `!map closer` draws it again with a closer look at the action, `!recap` the story so far, `!status` who has acted, `!go` move on now, `!start` begin the story"""


def new_state():
    return {
        "started": False,
        "begun": "",
        "round": 0,
        "from_notes": False,  # whether this story was opened from campaign notes
        "chapter": 0,
        "chapter_rounds": 0,  # rounds played since this chapter began
        "cursor": None,  # last message looked at for commands
        "round_start": None,  # messages after this one belong to the open round
        "deadline": 0,
        "players": {},  # Discord user id, or "web:" and a name -> character, mode, away, missed
        "skips": [],
        "ticked": [],
        "rolls_wanted": {},  # character -> why the dungeon master asked them to roll
        "rolls": {},  # character -> the one roll that counts this round
        "asked_at": "",  # the message that asked; only later rolls count
        "rolled_at": 0,
        "rolled_for": {},  # character -> the program's roll, when they didn't make theirs
        "greeted": [],
        "questions": [],
        "outbox": [],
        "recap": "",
        "background": {},  # character -> what they did while their player was away
        "party": {},
        "sheets": {},  # character -> the stats and pack the story has changed
        "shared": {},  # the same for the numbers the whole party has in common
        "shared_last": {},  # and why each of those last changed
        "reasons_kept": True,  # false for a game from before the reasons were saved
        "journals": {},  # character -> what they have written down in the story
        "facts": [],
        "next_fact": 1,
        "scenes": [],
        "maps": [],  # where everyone is in the newest scene
        "redraw": None,  # what a player said when asking for the newest map to be drawn again
        "known_maps": [],  # what stays put in places mapped lately
        "rounds": [],  # for the website's play page: recent rounds as the players saw them
        "chat": {},  # Discord message that is chat, not a turn -> the turn or question it's about
        "chat_since": "",  # where the round before this one began
        "talk": {},  # for the play page: turn or question -> Discord's reactions and replies
        "late_edits": [],  # turns changed after the scene that used them was written
        "talk_seen": 0,  # the last reaction or reply taken from the website
        "site_reactions": {},  # message -> emoji -> who chose it on the website
        "party_table": {},  # chat and notes -> website entry -> its Discord message and a mark of its text
        "story": [],  # for the website: one entry per chapter
        "places": [],  # for the website: where the party has been
        "pictured": [],  # names of what an art prompt has been posted for
        "words": {},  # character -> what their player wrote about them on the website
        "words_since": {},  # character -> when those words last changed
        "player_secrets": {},  # character -> their player's private note, scrambled
        "portraits": {},  # for the website: character -> who they are in this world
        "portrait_of": {},  # character -> the words their portrait was made from
        "portraits_due": [],  # characters whose portrait the story has outgrown
        "record": [],  # lasting things, kept for a later campaign
        "published": {},  # fingerprints of what GitHub was last given
        "secret": "",
        "failures": 0,
        "retry_at": 0,
        "told_about_failure": False,
        "calls": [],
        "told_about_limit": 0,  # when players last heard that the day's calls were used up
        "go": False,  # someone asked to move on now
        "start_wanted": False,  # someone asked to start, and Claude hasn't managed it yet
    }


def scramble(text):
    """Not encryption. It keeps the owner, who also plays, from reading a twist by accident."""
    return base64.b64encode(zlib.compress(text.encode("utf-8"))).decode("ascii")


def unscramble(text):
    return zlib.decompress(base64.b64decode(text)).decode("utf-8") if text else ""


def write_json(path, value):
    """Replace a file in one step, so a crash can't leave half a save."""
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding="utf-8")
    for attempt in range(5):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:  # Windows antivirus can hold a file for a moment
            if attempt == 4:
                raise
            time.sleep(0.2)


def next_cutoff(after, clock):
    """The first time the clock shows the cutoff (such as "20:00") after a moment."""
    hour, minute = map(int, clock.split(":"))
    start = datetime.fromtimestamp(after)
    cutoff = start.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if cutoff <= start:
        cutoff += timedelta(days=1)
    return cutoff.timestamp()


def load_characters(folder):
    """Character name -> profile text, from the character bible."""
    characters = {}
    for path in sorted(Path(folder).glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        text = path.read_text(encoding="utf-8-sig")
        title = text.lstrip().splitlines()[0] if text.strip() else ""
        if title.startswith("# "):
            characters[title[2:].strip()] = text
    return characters


class NotesError(Exception):
    """The campaign notes can't be used. The message gives nothing away."""


def load_notes(folder="", scrambled=None):
    """The dungeon master's private notes, as file name -> text. Empty if there are none.

    They are always.md plus chapter-0.md, chapter-1.md and so on, either in a folder
    or together in one scrambled file.
    """
    if folder:
        if not Path(folder).is_dir():
            raise NotesError("The secrets_folder in config.json doesn't exist.")
        files = {p.name: p.read_text(encoding="utf-8-sig") for p in Path(folder).glob("*.md")}
    elif scrambled and Path(scrambled).exists():
        try:
            files = json.loads(unscramble(Path(scrambled).read_text(encoding="utf-8").strip()))
        except (ValueError, zlib.error):
            files = None
        if not isinstance(files, dict):
            raise NotesError("The campaign notes file is damaged. Download the ZIP again.")
    else:
        return {}
    if "always.md" not in files or "chapter-0.md" not in files:
        raise NotesError("The campaign notes are incomplete. Download the ZIP again.")
    return files


class Game:
    def __init__(self, discord, config, data, characters, campaign, notes=None, site=None, archive=None,
                 library=None, book_folder=None, ask=claude_dm.ask, read_sheets=sheets.read, send_table=table.send, read_talk=talk.read, read_party=party_table.read,
                 now=time.time, log=print):
        self.discord = discord
        self.config = config
        self.data = Path(data)
        self.characters = characters
        self.campaign = campaign  # campaign.json, plus its guidance and world
        self.notes = notes or {}
        self.site = site  # the website's repository, if it follows the story
        self.archive = archive  # the private repository for the record, if there is one
        self.publish_after = {}
        self.library = library  # the private repository for the whole story in full, if there is one
        self.book_folder = Path(book_folder) if book_folder else None  # and a copy on this computer
        self.book = None  # the whole story, read when the game first needs it
        self.book_files = {}
        self.book_due = 0
        self.art_due = 0
        self.book_trouble = None
        self.ask = ask
        self.read_sheets = read_sheets
        self.sheets_read_at = 0
        self.sheets_trouble = None
        self.portraits_after = 0
        self.send_table = send_table
        self.table_sent = None
        self.table_after = 0
        self.table_trouble = None
        self.open_turns = []  # the open round's turns: name, text, message id, from the website
        self.talk = talk.Talk(self, read_talk)
        self.party_table = party_table.PartyTable(self, read_party)
        self.now = now
        self.log = log
        self.channel = config["channel_id"]
        self.state = new_state()
        self.state_file = self.data / "state.json"
        if self.state_file.exists():
            self.state.update({"reasons_kept": False}, **json.loads(self.state_file.read_text(encoding="utf-8")))

        for kept in ("maps", "known_maps"):  # drawn before the grid was made finer
            self.state[kept] = [minimap.finer(one) for one in self.state[kept]]
        if self.state["started"] and not self.state["rounds"]:  # saved before the play page existed
            self.add_round(self.state["scenes"][-1]["scene"])
        if self.state["from_notes"] and not self.notes:
            raise NotesError("This story needs its campaign notes, and they're missing. Download the ZIP again.")

    # Saving

    def save(self):
        write_json(self.state_file, self.state)

    def keep_copy(self):
        folder = self.data / "saves"
        folder.mkdir(exist_ok=True)
        write_json(folder / f"round-{self.state['round']:05}.json", self.state)
        for old in sorted(folder.glob("round-*.json"))[:-SAVES_KEPT]:
            old.unlink()

    # Discord

    def say(self, text):
        for part in split_text(text):
            self.discord.post(self.channel, part)

    def messages_after(self, message_id):
        """Messages from people, whether typed on Discord or sent from the website."""
        return [
            m for m in self.discord.messages_after(self.channel, message_id)
            if self.sender(m) and self.is_ordinary(m)
        ]

    def is_ordinary(self, message):
        return message.get("type", 0) in ORDINARY_MESSAGE_TYPES

    def queue(self, text):
        self.state["outbox"] += [
            {"text": part, "nonce": secrets.token_hex(8)} for part in split_text(text)
        ]

    def flush(self):
        while self.state["outbox"]:
            item = self.state["outbox"][0]
            try:
                posted = self.discord.post(item.get("channel", self.channel), item["text"], item["nonce"])
                if item.get("asks"):
                    self.state["asked_at"] = posted["id"]
            except DiscordError as error:
                # A missing art channel must not hold up the story.
                if "channel" not in item or error.status not in (403, 404):
                    raise
                self.log("The art prompt channel can't be used. Run Setup.bat to make it again.")
            self.state["outbox"].pop(0)
            self.save()

    # Players

    def match(self, text):
        """The character a player means by a typed name, or None."""
        text = text.strip().strip("<>").casefold()
        if not text:
            return None
        found = [name for name in self.characters if name.casefold().startswith(text)]
        return found[0] if len(found) == 1 else None

    def sender(self, message):
        """Who a message is from, as a key into the players, or None for other bots.

        The website posts through a Discord webhook named after the character. Only
        someone with Manage Webhooks on the server can make one.
        """
        author = message["author"]
        if not message.get("webhook_id"):
            return None if author.get("bot") else author["id"]
        for name in self.characters:
            if name.split()[0] == author.get("username"):
                holder = (u for u, p in self.state["players"].items() if p["character"] == name)
                return next(holder, WEBSITE + name)
        return None

    def played(self):
        return {player["character"]: player for player in self.state["players"].values()}

    def waits_for(self, player):
        return (
            player["mode"] == "wait"
            and not player["away"]
            and player["missed"] < MISSES_BEFORE_NOT_WAITING
            and player["character"] not in self.state["skips"]
        )

    def waiting_on(self, actions):
        return [
            name for name, player in self.played().items()
            if name not in actions and self.waits_for(player)
        ]

    # One look at Discord

    def tick(self):
        state = self.state
        self.flush()
        if state["cursor"] is None:
            state["cursor"] = self.discord.latest_message_id(self.channel)
            self.save()
        if not state["reasons_kept"]:
            self.recall_reasons()
        since = state["round_start"] if state["started"] else state["cursor"]
        messages = self.messages_after(since)
        go = False
        for message in messages:
            if int(message["id"]) <= int(state["cursor"]):
                continue
            state["cursor"] = message["id"]
            go = self.notice(message) or go
            self.save()
        if state["questions"] and self.may_play():
            self.answer_questions()
        if state["redraw"] is not None and self.may_play():
            self.redraw_maps()
        actions = {}
        if state["started"]:
            # Read from Discord each time, so edits and deletions count until the close.
            actions = self.turns_in(messages)
            self.tick_off(messages)
            self.maybe_close(actions, messages, go)
        elif state["start_wanted"] and self.may_play():
            self.play({}, state["cursor"])
        self.update_words(SHEETS_EVERY_SECONDS)
        self.talk.update()
        self.party_table.update()
        self.show_table(actions if state["round_start"] == since else {})
        self.update_portraits()
        self.keep_book()
        self.fetch_art()
        self.publish()

    def recall_reasons(self):
        """Once, after an update: find why the stats last changed in what was posted at the time."""
        posts = [m["content"] for m in self.discord.messages_after(self.channel, "0")
                 if m["author"].get("bot") and not m.get("webhook_id")] if self.state["started"] else []
        stats.recall(self.state, self.campaign, self.characters, posts)
        self.state["reasons_kept"] = True
        self.save()

    def is_action(self, message):
        text = message["content"].strip()
        return (
            self.sender(message) in self.state["players"]
            and bool(text)
            and not text.startswith(("!", "?", "("))
            and not self.website_roll(message)
            and not self.website_join(message)
            and not self.talk.about(message)
        )

    def website_join(self, message):
        return bool(message.get("webhook_id")) and message["content"].strip() == WEBSITE_JOIN

    def website_roll(self, message):
        found = message.get("webhook_id") and WEBSITE_ROLL.fullmatch(message["content"].strip())
        return int(found[1]) if found and 1 <= int(found[1]) <= 20 else None

    def turns_in(self, messages):
        """Actions, plus anyone whose turn so far is only the roll they were asked for."""
        turns = self.actions_in(messages)
        for name in self.state["rolls"]:
            turns.setdefault(name, [])
        return turns

    def count_roll(self, player, number, message):
        """Take the first roll from someone who was asked. Returns whether it counted."""
        state, name = self.state, player["character"]
        if (
            name not in state["rolls_wanted"] or name in state["rolls"]
            or not state["asked_at"] or int(message["id"]) <= int(state["asked_at"])
        ):
            return False
        state["rolls"][name] = number
        state["rolled_at"] = sent_at(message["id"])
        self.welcome_back(player)
        return True

    def actions_in(self, messages):
        actions, self.open_turns = {}, []
        for message in messages:
            if self.is_action(message):
                name, text = self.state["players"][self.sender(message)]["character"], message["content"].strip()
                actions.setdefault(name, []).append(text)
                self.open_turns.append([name, text, message["id"], bool(message.get("webhook_id"))])
        return actions

    def tick_off(self, messages):
        for message in messages:
            if self.is_action(message) and message["id"] not in self.state["ticked"]:
                self.state["ticked"].append(message["id"])
                self.save()
                self.tick_message(message)

    def tick_message(self, message, mark=TICK):
        try:
            self.discord.react(self.channel, message["id"], mark)
        except DiscordError:
            pass  # the tick is only a nicety

    def notice(self, message):
        """Deal with a message once. Returns True if it asks to move on now."""
        text = message["content"].strip()
        user = self.sender(message)
        if message.get("webhook_id"):
            if not text or text.startswith("(") or text.startswith("!") and text not in WEBSITE_COMMANDS:
                return False
            if user not in self.state["players"]:
                self.seat(user, user[len(WEBSITE):])
        player = self.state["players"].get(user)
        if text.startswith("!"):
            word, _, rest = text[1:].partition(" ")
            if word.lower() == "roll" and player:
                self.roll(player, message)
                return False
            return self.command(word.lower(), rest, user, player)
        if self.talk.file(message):
            return False
        if self.website_join(message):
            self.welcome_back(player)
            self.tick_message(message)
            return False
        number = self.website_roll(message)
        if number:
            if self.count_roll(player, number, message):
                self.tick_message(message)
            return False
        if not player:
            if text and not text.startswith("(") and user not in self.state["greeted"]:
                self.state["greeted"].append(user)
                self.say(f"Welcome! {self.free_characters()} Type `!help` to see how to play.")
        elif text.startswith("?"):
            if self.state["started"] and text.strip("? "):
                self.state["questions"].append({"character": player["character"], "text": text[1:].strip(), "id": message["id"]})
        elif self.state["started"] and self.is_action(message):
            self.welcome_back(player)
        return False

    def roll(self, player, message):
        number = random.randint(1, 20)
        counted = self.count_roll(player, number, message)
        cheer = {20: " Extraordinary!", 1: " Oh no."}.get(number, "")
        fun = "" if counted else " Just for fun."
        self.say(f"{TICK} {player['character'].split()[0]} rolled **{number}**.{cheer}{fun}")

    def welcome_back(self, player):
        player["away"] = False
        name = player["character"]
        if name in self.state["skips"]:
            self.state["skips"].remove(name)
        events = self.state["background"].get(name)
        if player["missed"] and events:
            self.say(
                f"Welcome back, {name}! Here's what you were up to:\n"
                + "\n".join(f"- {event}" for event in events)
                + "\nIf you'd rather it went differently, just say so. `!recap` has the rest."
            )
        player["missed"] = 0

    def free_characters(self):
        free = [name for name in self.characters if name not in self.played()]
        if not free:
            return "Every character has a player already."
        return "To join, type " + " or ".join(f"`!play {name.split()[0]}`" for name in free) + "."

    def command(self, word, rest, user, player):
        state = self.state
        name = player["character"] if player else None
        if word == "help":
            self.say(HELP)
        elif word == "play":
            self.join(rest, user)
        elif word == "recap":
            self.say(self.recap_for(name))
        elif word == "status":
            self.say(self.status())
        elif word == "map":
            how, _, said = rest.strip().partition(" ")
            if how.lower() not in MAP_AGAIN:
                self.show_maps(self.say)
            elif not player:
                self.say(self.free_characters())
            elif not state["maps"]:
                self.say(NO_MAP)
            elif state["redraw"] is None:
                state["redraw"] = said.strip()
                self.say("The dungeon master is drawing the map again. Give it a minute or two. The round carries on as it is.")
        elif word in ("notes", "journal"):
            self.say(self.notes_for(rest, name))
        elif word in ("sheet", "stats", "pack", "inventory", "party"):
            self.say(self.sheet_for("all" if word == "party" else rest, name))
        elif not player:
            if word in ("start", "go", "roll", "skip", "away", "around", "wait"):
                self.say(self.free_characters())
        elif word == "start":
            if state["started"]:
                self.say("The story is already under way. `!recap` catches you up.")
            elif not state["start_wanted"]:
                state["start_wanted"] = True
                self.say("The dungeon master is setting the scene. Give it a minute or two.")
        elif word == "go":
            return True
        elif word == "skip":
            target = self.match(rest) if rest.strip() else name
            if target not in self.played():
                self.say(f"I don't know who that is. Try `!skip {name.split()[0]}`.")
            else:
                if target not in state["skips"]:
                    state["skips"].append(target)
                self.say(f"This round will play around {target}, who will be busy in the background.")
        elif word == "away":
            player["away"] = True
            self.say(f"{name} will keep busy in the background. Just post when you're back.")
        elif word in ("around", "wait"):
            player["mode"] = word
            player["away"] = False
            player["missed"] = 0
            self.say(
                f"Rounds will wait for {name}, up to the daily cutoff." if word == "wait"
                else f"Rounds won't wait for {name}, but you're in whenever you post in time."
            )
        return False

    def join(self, wanted, user):
        name = self.match(wanted)
        if not name:
            self.say(self.free_characters())
            return
        owner = next((u for u, p in self.state["players"].items() if p["character"] == name), user)
        if owner.startswith(WEBSITE):
            # They have been playing from the website, and now they're here too.
            self.state["players"][user] = self.state["players"].pop(owner)
        elif owner != user:
            self.say(f"{name} already has a player. {self.free_characters()}")
            return
        else:
            self.seat(user, name)
        around = self.state["players"][user]["mode"] == "around"
        extra = " Rounds never wait for you, so drop in whenever you like." if around else ""
        begin = "" if self.state["started"] else " Once everyone is here, anyone can type `!start`."
        self.say(f"You are **{name}**.{extra}{begin}")

    def seat(self, user, name):
        around = name.split()[0].casefold() in [n.casefold() for n in self.campaign["play_around"]]
        self.state["players"][user] = {
            "character": name, "mode": "around" if around else "wait", "away": False, "missed": 0,
        }

    def recap_for(self, name):
        if not self.state["started"]:
            return "The story hasn't started yet."
        text = "**The story so far**\n" + self.state["recap"]
        events = self.state["background"].get(name)
        if events:
            text += f"\n\n**What {name} was doing**\n" + "\n".join(f"- {event}" for event in events)
        return text

    def show_maps(self, post):
        maps = self.state["maps"]
        for one in maps:
            post(minimap.draw(one))
        left_out = minimap.elsewhere(maps, self.characters)
        if left_out:
            post(left_out)
        if not maps and post == self.say:
            post(NO_MAP)

    def sheet_for(self, wanted, name):
        """Stats and packs: one character's, or everyone's."""
        wanted = wanted.strip()
        target = self.match(wanted) if wanted else name
        if target:
            return stats.describe(self.state, self.campaign, target)
        if wanted and wanted.casefold() != "all":
            return "I don't know who that is. Try `!party` to see everyone."
        return stats.describe_party(self.state, self.campaign, self.characters)

    def notes_for(self, wanted, name):
        target = self.match(wanted) if wanted.strip() else name
        return journal.describe(self.state, target) if target else "Whose notes? Try `!notes` and a character's name."

    def status(self):
        if not self.state["started"]:
            joined = ", ".join(self.played()) or "nobody yet"
            return f"The story hasn't started. Joined: {joined}. {self.free_characters()}"
        actions = self.turns_in(self.messages_after(self.state["round_start"]))
        waiting = self.waiting_on(actions)
        closes = datetime.fromtimestamp(self.state["deadline"])
        hour = closes.strftime("%I:%M %p").lstrip("0")
        dice = [name for name in self.state["rolls_wanted"] if name not in self.state["rolls"]]
        return (
            f"**Acted:** {', '.join(actions) or 'nobody yet'}\n"
            f"**Still open for:** {', '.join(waiting) or 'anyone who wants to add something'}\n"
            + (f"**Still to roll:** {', '.join(dice)}\n" if dice else "") +
            f"The round closes by {closes.strftime('%A')} at {hour}."
        )

    # Closing a round

    def maybe_close(self, actions, messages, go):
        state, now = self.state, self.now()
        if not actions:
            if go:
                self.say("Nobody has acted yet, so the story is holding for the first move.")
            if now >= state["deadline"]:
                state["deadline"] = next_cutoff(now, self.config["cutoff"])
                self.save()
            return
        if go:
            state["go"] = True
            self.save()
        # An edit counts as well, so nobody is caught in the middle of fixing a typo.
        last = max([changed_at(m) for m in messages if self.is_action(m)] + [state["rolled_at"]])
        pause = self.config["settle_seconds"]
        if not all(actions.values()):
            pause = max(pause, ONLY_ROLLED_SECONDS)
        settled = now - last >= pause
        everyone = settled and not self.waiting_on(actions)
        if (everyone or state["go"] or now >= state["deadline"]) and self.may_play():
            self.play(actions, messages[-1]["id"] if messages else state["cursor"])

    def may_call(self):
        """Whether Claude may be asked now: not during a retry pause or over the daily limit."""
        now = self.now()
        self.state["calls"] = [t for t in self.state["calls"] if now - t < 86400]
        return now >= self.state["retry_at"] and len(self.state["calls"]) < self.config["max_calls_per_day"]

    def may_play(self):
        """The same, for something players are waiting on. They hear about it if the daily limit is in the way."""
        if self.may_call():
            return True
        state, now, limit = self.state, self.now(), self.config["max_calls_per_day"]
        if now >= state["retry_at"] and now - state["told_about_limit"] >= LIMIT_TOLD_EVERY:
            state["told_about_limit"] = now
            self.save()
            self.log(f"Claude has been asked {limit} times in 24 hours, which is the limit in config.json "
                     "(max_calls_per_day). The game waits until that eases.")
            when = ""
            if limit > 0:
                frees = datetime.fromtimestamp(state["calls"][-limit] + 86400)
                when = f" around {frees.strftime('%I:%M %p').lstrip('0')}"
            self.say(f"The dungeon master has reached today's limit and will carry on by itself{when}. "
                     "Everything you've written is safe. Whoever runs the game can raise the limit: "
                     "it's `max_calls_per_day` in config.json.")
        return False

    def ask_claude(self, prompt, schema):
        self.state["calls"].append(self.now())
        self.save()
        folder = self.data / "empty"
        folder.mkdir(exist_ok=True)
        return self.ask(prompt, schema, folder, self.config["model"])

    def call(self, prompt, schema):
        """Ask Claude, and return None if it could not answer."""
        state = self.state
        try:
            answer = self.ask_claude(prompt, schema)
        except ClaudeError as error:
            wait = RETRY_MINUTES[min(state["failures"], len(RETRY_MINUTES) - 1)]
            state["failures"] += 1
            state["retry_at"] = self.now() + wait * 60
            self.save()
            self.log(f"{error}. Trying again in {wait} minutes.")
            if not state["told_about_failure"]:
                state["told_about_failure"] = True
                self.save()
                if NEEDS_A_PERSON.search(str(error)):
                    self.say("The dungeon master has been signed out of Claude. Everything you've written is safe. "
                             "Whoever runs the game: open Setup.bat on the computer, and the story carries on.")
                else:
                    self.say("The dungeon master needs a breather. Everything you've written is safe, "
                             "and the story will carry on by itself.")
            return None
        state.update(failures=0, retry_at=0, told_about_failure=False)
        return answer

    def play(self, actions, last_message):
        """Get the next scene from Claude, save what changed, and post it."""
        state = self.state
        opening = not state["started"]
        self.update_words(60)
        absent = [name for name in self.characters if name not in actions]
        if opening:
            absent = [name for name in self.characters if name not in self.played()]
        self.log("Writing the opening." if opening else f"Round {state['round']} closed. Writing the next scene.")
        # Anyone who was asked and hasn't rolled by now has it done for them.
        for name in state["rolls_wanted"]:
            if name not in state["rolls"] and name not in state["rolled_for"]:
                state["rolled_for"][name] = random.randint(1, 20)
        self.show_table(actions, writing=True)
        result = self.call(self.scene_prompt(actions, absent, opening), claude_dm.SCENE_SCHEMA)
        if result is None:
            return
        if not str(result["scene"]).strip():
            state["retry_at"] = self.now() + RETRY_MINUTES[0] * 60
            self.save()
            return

        for name, player in self.played().items():
            if name in actions:
                player["missed"] = 0
                state["background"].pop(name, None)
            elif not opening:
                player["missed"] += 1
        for item in result["background"]:
            if item["character"] in absent and item["event"].strip():
                events = state["background"].setdefault(item["character"], [])
                events.append(item["event"].strip())
                del events[:-5]
        for item in result["party"]:
            if item["character"] in self.characters:
                state["party"][item["character"]] = item["status"]
        changes = stats.apply(
            state, self.campaign, self.characters, absent, result["stat_changes"], result["pack_changes"],
            state["round"] + 1)
        changes += journal.add(state, self.characters, result["journal"], state["round"] + 1)
        state["maps"] = minimap.tidy(
            result["maps"], state["maps"], state["known_maps"], self.characters, self.campaign.get("map_icons", {}),
            self.log)
        state["known_maps"] = minimap.remember(state["known_maps"], state["maps"])
        state["facts"] = [f for f in state["facts"] if f["number"] not in result["facts_retire"]]
        for fact in result["facts_add"]:
            state["facts"].append({"number": state["next_fact"], **fact})
            state["next_fact"] += 1
        state["recap"] = result["recap"]
        state["secret"] = scramble(result["secret_notes"])
        if opening:
            state["begun"] = datetime.fromtimestamp(self.now()).strftime("%Y-%m-%d-%H%M")
        self.note_for_website(result)
        today = datetime.fromtimestamp(self.now()).strftime("%Y-%m-%d")
        state["record"] += [
            {"kind": item["kind"], "text": item["text"].strip(), "chapter": state["chapter"], "date": today}
            for item in result["record"] if item["kind"] in record.KINDS and item["text"].strip()
        ]
        state["chapter_rounds"] += not opening
        if opening:
            state["from_notes"] = bool(self.notes)
        elif state["from_notes"] and result["chapter"] == state["chapter"] + 1:
            # One step at a time, and never past the last chapter there is.
            if f"chapter-{result['chapter']}.md" in self.notes:
                state.update(chapter=result["chapter"], chapter_rounds=0, portraits_due=list(self.played()))
        written = "\n".join(f"{name}: {' / '.join(texts)}" for name, texts in actions.items())
        if state["rounds"]:
            state["rounds"][-1].update(
                turns=self.open_turns,
                rolls={**state["rolled_for"], **state["rolls"]})
        state["scenes"] = (state["scenes"] + [{"actions": written, "scene": result["scene"]}])[-RECENT_SCENES:]

        now = self.now()
        # A scene posted just before the cutoff stays open until the next day's.
        deadline = next_cutoff(now + self.config["min_open_hours"] * 3600, self.config["cutoff"])
        if result["big_moment"]:
            deadline = next_cutoff(deadline, self.config["cutoff"])
        state.update(
            started=True, round=state["round"] + 1, chat_since=state["round_start"] or "", round_start=last_message,
            deadline=deadline, skips=[], ticked=[], go=False, start_wanted=False,
        )
        self.add_round(result["scene"])
        if state["rolled_for"]:
            self.queue("\n".join(f"{TICK} The die rolled **{number}** for {name.split()[0]}."
                                 for name, number in state["rolled_for"].items()))
        self.queue(result["scene"])
        state["redraw"] = None
        self.show_maps(self.queue)
        if changes:
            self.queue("\n".join(changes))
        self.ask_for_rolls(result["roll_for"])
        self.queue_art(result["pictures"])
        self.save()
        self.keep_copy()
        self.book_due = 0
        self.flush()
        self.log(f"Round {state['round']} is open.")

    def add_round(self, scene):
        new = {"number": self.state["round"], "scene": scene, "turns": [], "rolls": {}, "answers": []}
        if self.state["maps"]:
            new["maps"] = minimap.for_website(self.state["maps"])
        self.state["rounds"] = (self.state["rounds"] + [new])[-table.ROUNDS_SHOWN:]

    def show_table(self, actions, writing=False):
        """Keep the website's play page current. A problem here never holds up the game."""
        address, key, now = self.campaign.get("website"), self.config["sheets_key"], self.now()
        if not address or not key:
            return
        done = {**actions, **self.state["rolls"]}
        turns = self.open_turns if actions else []
        contents = table.view(self.state, turns, self.waiting_on(done) if self.state["started"] else [], writing)
        contents.update(stats.view(self.state, self.campaign, self.characters))
        contents.update(ground=minimap.key(), talk=self.talk.view(), journal=journal.view(self.state),
                        **self.party_table.view())
        due = now >= self.table_after
        if not due and (contents == self.table_sent or self.table_trouble):
            return
        trouble = None
        try:
            self.send_table(address, key, contents)
            self.table_sent = contents
            self.table_after = now + TABLE_EVERY_SECONDS
        except SheetsError as error:
            trouble = str(error)
            self.table_after = now + TABLE_RETRY_SECONDS
            if trouble != self.table_trouble:
                self.log(f"The website's play page wasn't updated: {trouble}. The game carries on.")
        self.table_trouble = trouble

    def ask_for_rolls(self, wanted):
        self.state.update(rolls_wanted={}, rolls={}, rolled_for={}, asked_at="", rolled_at=0)
        for item in wanted[:2]:
            name = self.match(item["character"])
            if name in self.played():
                self.state["rolls_wanted"][name] = " ".join(item["reason"].split())[:120]
        if self.state["rolls_wanted"]:
            lines = [f"{TICK} **{name.split()[0]}**, roll {reason}".rstrip(" .") + "."
                     for name, reason in self.state["rolls_wanted"].items()]
            self.queue("\n".join(lines) + "\nType `!roll`, or use the button on the website.")
            self.state["outbox"][-1]["asks"] = True

    def queue_art(self, pictures):
        channel = self.config.get("art_channel_id")
        if not channel:
            return
        ours = {slug(name) for name in self.characters} | {slug(name.split()[0]) for name in self.characters}
        done = {slug(name) for name in self.state["pictured"] + self.campaign["art"]["already_drawn"]} | ours
        new = []
        for picture in pictures:
            name = picture["name"].strip()[:40]
            if picture["kind"] in art.KINDS and picture["looks"].strip() and slug(name) and slug(name) not in done:
                done.add(slug(name))
                new.append((picture["kind"], name, picture["looks"]))
        for kind, name, looks in new[:PICTURES_PER_ROUND]:
            self.state["pictured"].append(name)
            self.state["outbox"].append(
                {"text": art.prompt(kind, name, self.first_names(looks), self.campaign["art"],
                                    [n.split()[0] for n in self.characters]), "nonce": secrets.token_hex(8), "channel": channel})

    # The website

    def first_names(self, text):
        """The website is public, so characters go by first name there."""
        for name in self.characters:
            first, _, surname = name.partition(" ")
            if surname:
                text = text.replace(name, first).replace(surname, first)
        return text.strip()

    def note_for_website(self, result):
        """Keep what a scene adds to the public story. Called before the chapter moves on."""
        state = self.state
        text = self.first_names(result["chapter_story"])[:3000]
        if text:
            entry = {"chapter": state["chapter"], "title": self.first_names(result["chapter_title"])[:80], "text": text}
            state["story"] = [e for e in state["story"] if e["chapter"] != state["chapter"]] + [entry]
        been = {place["name"].casefold() for place in state["places"]}
        for place in result["places_found"]:
            name = self.first_names(place["name"])[:60]
            if name and name.casefold() not in been:
                been.add(name.casefold())
                about = self.first_names(place["about"])[:400]
                state["places"].append({"name": name, "about": about, "lat": place["lat"], "lon": place["lon"]})

    def publish(self):
        """Send anything new to GitHub. A problem here never holds up the game."""
        state = self.state
        if self.site and (state["story"] or state["portraits"]):
            portraits = website.by_id(state["portraits"])
            self.publish_one("website", json.dumps([state["story"], state["places"], portraits]),
                             lambda _: website.publish(self.site, state["story"], state["places"], portraits))
        if self.archive and state["begun"]:
            where = record.path(self.campaign["id"], state["begun"])
            self.publish_one("record", record.render(self.campaign["name"], state, unscramble(state["secret"]),
                             stats.describe_party(state, self.campaign, self.characters)),
                             lambda text: self.archive.save(where, text, "Update the record"))
        if self.library and self.book_files:
            self.publish_one("book", json.dumps(self.book_files), lambda _: self.send_book(),
                             f" Check that {self.campaign['book_repository']} exists and that the GitHub key includes it.")

    def send_book(self):
        for name, text in self.book_files.items():
            self.library.save(f"{self.state['begun']}/{name}", text, "Update the story")

    def keep_book(self):
        """Write down the whole story in full. A problem here never holds up the game."""
        state, now = self.state, self.now()
        if not state["begun"] or now < self.book_due:
            return
        self.book_due = now + BOOK_EVERY_SECONDS
        kept = self.data / f"book-{state['begun']}.json"
        try:
            if not self.book:
                self.book = json.loads(kept.read_text(encoding="utf-8")) if kept.exists() else (
                    book.gather(self.data / "saves", state["begun"]))
            book.absorb(self.book, state, now)
            since = state["chat_since"] if self.book["messages"] else ""
            book.add_messages(self.book, self.discord.messages_after(self.channel, since or "0"), since or "0", self.name_of)
            write_json(kept, self.book)
            self.book_files = book.files(self.book, self.campaign["name"], [q["text"] for q in state["questions"]])
            if self.book_folder:
                book.write(self.book_folder / state["begun"], self.book_files)
            self.book_trouble = None
        except (DiscordError, OSError, ValueError) as error:
            trouble = str(error) if isinstance(error, DiscordError) else type(error).__name__
            if trouble != self.book_trouble:
                self.log(f"The full story wasn't written down just now: {trouble}. It will be tried again within the hour.")
            self.book_trouble = trouble

    def fetch_art(self):
        """Copy pictures that were added to the private repository to this computer."""
        if not self.library or not self.book_folder or self.now() < self.art_due:
            return
        self.art_due = self.now() + ART_EVERY_SECONDS
        try:
            if book.fetch_art(self.library, self.book_folder / "art"):
                self.art_due = 0
        except (GitHubError, OSError):
            self.art_due = self.now() + BOOK_EVERY_SECONDS

    def name_of(self, message):
        """Who posted something, for the whole story."""
        sender = self.sender(message)
        if not sender:
            return "Dungeon master" if message["author"].get("bot") and not message.get("webhook_id") else "Website"
        player = self.state["players"].get(sender)
        name = player["character"] if player else sender[len(WEBSITE):] if sender.startswith(WEBSITE) else "A visitor"
        return name.split()[0] if player else name

    def publish_one(self, what, content, send, advice=" The GitHub key may have expired. Run Setup.bat to make a new one."):
        mark = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if mark == self.state["published"].get(what) or self.now() < self.publish_after.get(what, 0):
            return
        try:
            send(content)
        except GitHubError as error:
            refused = error.status in (401, 403, 404)
            self.publish_after[what] = self.now() + (6 * 3600 if refused else 1800)
            advice = advice if refused else ""
            self.log(f"The {what} wasn't updated: {error}.{advice} The game carries on.")
            return
        self.state["published"][what] = mark
        self.save()
        self.log(f"The {what} is up to date.")

    def answer_questions(self):
        asked = [{"character": q["character"], "text": q["text"]} for q in self.state["questions"]]
        prompt = self.context() + "\n\n# Quick questions to answer\n\n" + json.dumps(asked, ensure_ascii=False, indent=1)
        result = self.call(prompt, claude_dm.ANSWER_SCHEMA)
        if result is None:
            return
        asked, self.state["questions"] = self.state["questions"], []
        if self.state["rounds"]:
            asked = [[q["character"], q["text"], *([q["id"]] if "id" in q else [])] for q in asked]
            self.state["rounds"][-1]["answers"].append({"asked": asked, "answer": result["answer"]})
        self.queue(result["answer"])
        self.book_due = 0
        self.save()
        self.flush()

    def redraw_maps(self):
        """Draw where everyone is once more, without touching the scene, the turns or the round."""
        state = self.state
        task = (
            "# Draw the map again\n\nA player asked for a better map of your newest scene. Give only `maps`, following the "
            "instructions for that field. The story hasn't moved on: show everyone where they stood when that scene ended, "
            "and nothing the players have done or said since. Draw a close-up of wherever the action is, with the people "
            "there spread over most of it, and check it against the scene for anyone missing. Every player's character on "
            "the maps you drew must be on one of these too."
        )
        if state["redraw"]:
            task += ("\n\nWhat the player said about it, to follow only where the scene agrees:\n"
                     + json.dumps(state["redraw"], ensure_ascii=False))
        result = self.call(self.context() + "\n\n" + task, claude_dm.MAP_SCHEMA)
        if result is None:
            return
        state["redraw"] = None
        maps = minimap.tidy(result["maps"], state["maps"], state["known_maps"], self.characters,
                            self.campaign.get("map_icons", {}), self.log)
        if not maps or minimap.who(state["maps"]) - minimap.who(maps):
            self.log("The new map left someone out, so the old one stays.")
            self.queue("The new map didn't come out right, so the old one stays. You can ask again with `!map closer`.")
        else:
            state["maps"] = maps
            state["known_maps"] = minimap.remember(state["known_maps"], maps)
            if state["rounds"]:
                state["rounds"][-1]["maps"] = minimap.for_website(maps)
            self.show_maps(self.queue)
            self.book_due = 0
        self.save()
        self.flush()

    # What players write about their characters

    def update_words(self, every):
        """Read the players' words again, unless that was tried moments ago."""
        address, now = self.campaign.get("website"), self.now()
        if not address or now - self.sheets_read_at < every:
            return
        self.sheets_read_at = now
        trouble = None
        try:
            try:
                found = self.read_sheets(address, self.config["sheets_key"])
            except SheetsError as error:
                if error.status != 401:
                    raise
                trouble = ("The website doesn't accept the key for players' private notes. "
                           "Run Setup.bat to see it, and paste it into Cloudflare")
                found = self.read_sheets(address)
        except SheetsError as error:
            found, trouble = None, str(error)
        if trouble and trouble != self.sheets_trouble:
            self.log(f"{trouble}. The game carries on with what it already has.")
        self.sheets_trouble = trouble
        if found is None:
            return
        state, changed = self.state, False
        for name in self.characters:
            sheet = found.get(website.character_id(name), {"words": {}, "secret": None})
            if sheet["words"] != state["words"].get(name, {}):
                state["words"][name] = sheet["words"]
                state["words_since"][name] = now
                changed = True
            if sheet["secret"] is not None and sheet["secret"] != unscramble(state["player_secrets"].get(name, "")):
                state["player_secrets"][name] = scramble(sheet["secret"])
                changed = True
        if changed:
            self.save()

    def update_portraits(self):
        """Write the "who you are in this world" pages that are out of date.

        They are an extra, so they use at most half of the day's calls, and a problem
        here is never announced and never holds up the story.
        """
        state, now = self.state, self.now()
        if not self.site or now < self.portraits_after:
            return
        due = [
            name for name in self.characters
            if name in state["portraits_due"]
            or self.portrait_source(name) != state["portrait_of"].get(name, "")
            and now - state["words_since"].get(name, 0) >= SHEETS_SETTLE_SECONDS
        ]
        if not due or not self.may_call() or len(state["calls"]) >= self.config["max_calls_per_day"] / 2:
            return
        self.log("Writing character portraits for the website.")
        try:
            result = self.ask_claude(self.portrait_prompt(due), claude_dm.PORTRAIT_SCHEMA)
        except ClaudeError as error:
            self.portraits_after = now + 3600
            self.log(f"{error}. Trying the portraits again in an hour.")
            return
        for item in result["portraits"]:
            text = self.first_names(item["text"])[:LONGEST_PORTRAIT]
            if item["character"] in due and text:
                state["portraits"][item["character"]] = text
        for name in due:
            state["portrait_of"][name] = self.portrait_source(name)
        state["portraits_due"] = []
        self.save()

    def portrait_source(self, name):
        """Changes when the player's words or the character's profile do, so the portrait follows."""
        words = self.state["words"].get(name)
        if not words and name not in self.state["portraits"]:
            return ""
        source = json.dumps(words or {}, sort_keys=True) + self.characters[name]
        return hashlib.sha256(source.encode("utf-8")).hexdigest()

    def words_for_claude(self, names):
        """As JSON, so nothing a player types can pass for part of the request."""
        words = {
            name: {sheets.FIELDS[field]: text for field, text in self.state["words"][name].items()}
            for name in names if self.state["words"].get(name)
        }
        return json.dumps(words, ensure_ascii=False, indent=1) if words else ""

    def portrait_prompt(self, names):
        """Portraits are public, so this holds nothing secret for Claude to let slip."""
        state = self.state
        sections = [
            ("How to run this campaign", self.campaign["guidance"]),
            ("The world everyone knows", self.campaign["world"]),
            ("Character profiles", "\n\n".join(self.characters[name] for name in names)),
            ("What players wrote about their own characters", self.words_for_claude(names)),
            ("The story so far", "\n\n".join(f"{e['title']}\n\n{e['text']}" for e in state["story"])),
            ("The party now", "\n".join(f"- {n}: {state['party'][n]}" for n in names if n in state["party"])),
            ("Their portraits until now", "\n\n".join(
                f"{n}:\n{state['portraits'][n]}" for n in names if n in state["portraits"])),
            ("Write portraits", f"Write one for each of these characters: {', '.join(names)}."),
        ]
        return "\n\n".join(f"# {title}\n\n{body}" for title, body in sections if body.strip())

    # What Claude is told

    def uses_notes(self):
        """A story that began without notes carries on without them."""
        return bool(self.notes) and (self.state["from_notes"] or not self.state["started"])

    def chapter_notes(self):
        if not self.uses_notes():
            return ""
        chapter = self.state["chapter"]
        return f"{self.notes['always.md']}\n\n# Current chapter: {chapter}\n\n{self.notes[f'chapter-{chapter}.md']}"

    def context(self):
        state = self.state
        facts = "\n".join(f"{f['number']}. [{f['label']}] {f['text']}" for f in state["facts"])
        party = "\n".join(f"- {name}: {status}" for name, status in state["party"].items())
        background = "\n".join(
            f"- {name}: {' '.join(events)}" for name, events in state["background"].items()
        )
        scenes = "\n\n".join(
            f"Players did:\n{s['actions'] or '(the story opened)'}\n\nYou wrote:\n{s['scene']}"
            for s in state["scenes"]
        )
        sections = [
            ("How to run this campaign", self.campaign["guidance"]),
            ("The world everyone knows", self.campaign["world"]),
            ("Character profiles", "\n\n".join(self.characters.values())),
            ("What players wrote about their own characters", self.words_for_claude(self.characters)),
            ("Your private campaign notes. Never reveal them", self.chapter_notes()),
            ("Your secret_notes from last time", unscramble(state["secret"])),
            ("Saved facts", facts),
            ("The party now", party),
            ("Stats and packs now", stats.for_claude(state, self.campaign, self.characters)),
            ("What characters have written down", journal.for_claude(state)),
            ("The maps you drew for the newest scene", minimap.for_claude(state["maps"])),
            ("Where a close-up would help", minimap.crowded(state["maps"])),
            ("Places you have mapped before", minimap.for_claude(
                [m for m in state["known_maps"] if m["name"] not in [now["name"] for now in state["maps"]]])),
            ("What absent characters have been doing", background),
            ("Pictures already asked for", ", ".join(state["pictured"])),
            ("The story so far", state["recap"]),
            ("Recent scenes, oldest first", scenes),
        ]
        return "\n\n".join(f"# {title}\n\n{body}" for title, body in sections if body.strip())

    def scene_prompt(self, actions, absent, opening):
        away = f"Absent characters, who each need a background event: {', '.join(absent) or 'none'}."
        if opening:
            playing = ", ".join(self.played())
            plan = (
                "Open the current chapter from your private campaign notes. Then"
                if self.uses_notes() else
                "First settle the hidden truth of a short chapter of about seven rounds in secret_notes: what is "
                "really going on, two or three ways it could end, and a surprise. Then"
            )
            task = (
                f"# Open the story\n\n{plan} write an opening scene "
                "that brings the party together, gives each player something to respond to, and hints at a mystery.\n\n"
                f"Characters with players: {playing}.\n{away}"
            )
        else:
            rolls = {**self.state["rolled_for"], **self.state["rolls"]}
            reasons = self.state["rolls_wanted"]
            acted = [
                {"character": name, "roll": rolls.get(name) or random.randint(1, 20),
                 "roll_was_asked_for": reasons.get(name, ""), "player_typed": texts}
                for name, texts in actions.items()
            ]
            missed = [
                {"character": name, "roll": rolls[name], "roll_was_asked_for": reason}
                for name, reason in reasons.items() if name not in actions
            ]
            if missed:
                away += "\n\nRolls made for absent characters:\n" + json.dumps(missed, ensure_ascii=False, indent=1)
            task = (
                f"# Write the next scene\n\nThis is round {self.state['chapter_rounds'] + 1} of the chapter.\n\n"
                "What the players did this round:\n"
                f"{json.dumps(acted, ensure_ascii=False, indent=1)}\n\n{away}"
            )
        # Only for scenes. Answers to quick questions are too direct to risk it.
        secrets_told = {name: unscramble(text) for name, text in self.state["player_secrets"].items()}
        secrets_told = {name: text for name, text in secrets_told.items() if text}
        if secrets_told:
            task = ("# Private notes from players, for you alone\n\n"
                    + json.dumps(secrets_told, ensure_ascii=False, indent=1) + "\n\n" + task)
        return self.context() + "\n\n" + task
