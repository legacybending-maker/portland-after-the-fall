"""Run with: python -m unittest   (needs no Discord, Claude or internet)"""

import base64
import json
import os
import subprocess
import sys
import random
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

import art
import background
import book
import claude_dm
import dm
import minimap
import party_table
import sheets
import stats
import table
import talk
from claude_dm import ClaudeError
from discord_api import Discord, DiscordError, split_text
from github import GitHubError, Repository
from sheets import SheetsError
from website import PROGRESS, WORLD, publish
from game import Game, NotesError, load_characters, load_notes, next_cutoff, scramble

TICK = "\N{GAME DIE}"
NOON = datetime(2026, 12, 26, 12, 0).timestamp()
PARTY = {name: f"# {name}" for name in ("Jeff Ironwood-Hunt", "Erika", "William", "Quinlan", "Maegen")}
CAMPAIGN, _ = dm.load_campaign(dm.DEFAULTS)
JEFF, MAEGEN = "Jeff Ironwood-Hunt", "Maegen"


def scene(**changes):
    result = {
        "scene": "The river hums.", "recap": "It began.", "background": [], "party": [],
        "stat_changes": [], "pack_changes": [], "journal": [], "maps": [],
        "facts_add": [], "facts_retire": [], "secret_notes": "TWIST", "big_moment": False, "chapter": 0,
        "pictures": [], "record": [], "roll_for": [], "chapter_title": "", "chapter_story": "", "places_found": [],
    }
    result.update(changes)
    return result


class FakeDiscord:
    def __init__(self, table):
        self.table, self.messages, self.posts, self.ticks, self.fail = table, [], [], [], False
        self.elsewhere, self.closed = [], []
        self.table_talk, self.siblings = [], {}
        self.added, self.replied_to, self.who, self.asked_who = [], [], {}, 0

    def latest_message_id(self, channel):
        return self.messages[-1]["id"] if self.messages else "0"

    def messages_after(self, channel, message_id):
        return [dict(m) for m in self.messages if int(m["id"]) > int(message_id)]

    def post(self, channel, text, nonce=None, reply_to=None):
        if self.fail:
            raise DiscordError("down", 503)
        if channel in self.closed:
            raise DiscordError("gone", 404)
        if channel == "3":
            self.table_talk.append(self.table.message("bot", text, bot=True))
            return self.table_talk[-1]
        if channel != "1":
            self.elsewhere.append((channel, text))
            return
        self.posts.append(text)
        self.replied_to.append(reply_to)
        return self.table.add("bot", text, bot=True)

    def sibling(self, channel, name):
        return self.siblings.get(name)

    def recent(self, channel, count):
        return [dict(m) for m in self.table_talk[-count:]]

    def mine(self, message_id):
        found = next((m for m in self.table_talk if m["id"] == message_id), None)
        if not found:
            raise DiscordError("gone", 404)
        return found

    def edit(self, channel, message_id, text):
        self.mine(message_id)["content"] = text

    def delete(self, channel, message_id):
        self.table_talk.remove(self.mine(message_id))

    def react(self, channel, message_id, emoji):
        if emoji == TICK:
            self.ticks.append(message_id)
        else:
            self.added.append((message_id, emoji))

    def unreact(self, channel, message_id, emoji):
        self.added.remove((message_id, emoji))

    def reactors(self, channel, message_id, emoji):
        self.asked_who += 1
        return self.who[message_id, emoji]


class Table(unittest.TestCase):
    """A pretend family at a pretend Discord, with a clock the test moves."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        self.clock, self.count = NOON, 0
        self.discord = FakeDiscord(self)
        self.prompts, self.replies, self.logs = [], [], []
        self.config = dict(dm.DEFAULTS, channel_id="1")
        self.notes, self.site, self.archive = {}, None, None
        self.library, self.book_folder = None, None
        self.sheets, self.sheet_reads = {}, []
        self.shown, self.table_error = [], None
        self.site_talk = []
        self.site_party = {"chat": [], "notes": []}
        self.game = self.new_game()

    def new_game(self):
        return Game(self.discord, self.config, self.data, PARTY, CAMPAIGN, self.notes, self.site, self.archive,
                    self.library, self.book_folder, ask=self.ask,
                    read_sheets=self.read_sheets, send_table=self.send_table, read_talk=self.read_talk,
                    read_party=self.read_party, now=lambda: self.clock, log=self.logs.append)

    def read_sheets(self, address, key=""):
        self.sheet_reads.append(key)
        if isinstance(self.sheets, Exception):
            raise self.sheets
        return self.sheets

    def send_table(self, address, key, contents):
        if self.table_error:
            raise self.table_error
        self.shown.append(json.loads(json.dumps(contents)))

    def read_talk(self, address, key, after):
        if isinstance(self.site_talk, Exception):
            raise self.site_talk
        return [e for e in self.site_talk if e["n"] > after]

    def read_party(self, address, key):
        if isinstance(self.site_party, Exception):
            raise self.site_party
        return self.site_party

    def ask(self, prompt, schema, folder, model):
        self.prompts.append(prompt)
        usual = {"portraits": []} if schema is claude_dm.PORTRAIT_SCHEMA else scene()
        reply = self.replies.pop(0) if self.replies else usual
        if isinstance(reply, Exception):
            raise reply
        return reply

    def message(self, user, text, bot=False):
        self.count += 1
        number = ((int(self.clock * 1000) - 1420070400000) << 22) + self.count
        return {"id": str(number), "type": 0, "content": text, "author": {"id": user, "bot": bot}}

    def add(self, user, text, bot=False):
        self.discord.messages.append(self.message(user, text, bot))
        return self.discord.messages[-1]

    def says(self, user, text):
        message = self.add(user, text)
        self.game.tick()
        return message

    def website(self, name, text):
        message = self.add("webhook", text, bot=True)
        message["webhook_id"] = "9"
        message["author"]["username"] = name
        self.game.tick()
        return message

    def later(self, minutes):
        self.clock += minutes * 60
        self.game.tick()

    def begin(self, *names):
        self.game.tick()
        for name in names or ("jeff", "erika", "william", "quinlan", "maegen"):
            self.says(name, f"!play {name}")
        self.says("jeff", "!start")
        self.assertTrue(self.game.state["started"])
        self.prompts.clear()
        self.discord.posts.clear()


class Rounds(Table):
    def test_closes_without_waiting_for_maegen(self):
        self.begin()
        for user in ("jeff", "erika", "william"):
            self.says(user, "I look around")
        self.later(10)
        self.assertEqual(self.prompts, [])
        self.says("quinlan", "I become a heron")
        self.assertEqual(self.prompts, [], "leaves a moment for afterthoughts")
        self.replies = [scene(background=[
            {"character": MAEGEN, "event": "Fixed the stove."},
            {"character": JEFF, "event": "Must be ignored: Jeff acted."}])]
        self.later(3)
        self.assertEqual(len(self.prompts), 1)
        self.assertIn("I become a heron", self.prompts[0])
        self.assertIn("Absent characters, who each need a background event: Maegen.", self.prompts[0])
        self.assertEqual(self.game.state["background"], {MAEGEN: ["Fixed the stove."]})
        self.assertEqual(self.discord.posts, ["The river hums."])
        self.later(3)
        self.assertEqual(len(self.prompts), 1, "one scene per round")
        self.says("maegen", "I pack lunch")
        self.assertIn("Fixed the stove.", self.discord.posts[-1])
        self.says("maegen", "and tea")
        self.assertEqual(len([p for p in self.discord.posts if "Welcome back" in p]), 1)

    def test_maegen_counts_when_in_time(self):
        self.begin()
        for user in ("maegen", "jeff", "erika", "william", "quinlan"):
            self.says(user, f"{user} acts")
        self.later(3)
        self.assertIn("maegen acts", self.prompts[0])
        self.assertIn("background event: none", self.prompts[0])

    def test_cutoff_and_missed_rounds(self):
        self.begin()
        self.says("jeff", "I knock")
        self.later(7 * 60)
        self.assertEqual(self.prompts, [])
        self.later(61)
        self.assertEqual(len(self.prompts), 1)
        self.says("jeff", "I knock again")
        self.later(24 * 60)
        self.assertEqual(len(self.prompts), 2)
        self.says("jeff", "And again")
        self.later(3)
        self.assertEqual(len(self.prompts), 3, "after two missed rounds nobody is waited for")
        self.says("erika", "Hello!")
        self.assertEqual(self.game.waiting_on({}), [JEFF, "Erika"])

    def test_quiet_day_holds(self):
        self.begin()
        self.later(3 * 24 * 60)
        self.assertEqual(self.prompts, [])
        self.says("jeff", "I knock")
        self.later(3)
        self.assertEqual(self.prompts, [], "a fresh cutoff, not an instant close")

    def test_moving_on(self):
        self.begin()
        self.says("jeff", "!go")
        self.assertEqual(self.prompts, [])
        self.says("jeff", "I knock")
        self.says("erika", "!skip william")
        self.says("quinlan", "!away")
        self.says("erika", "!skip")
        self.later(3)
        self.assertEqual(len(self.prompts), 1)
        self.assertEqual(sorted(self.game.waiting_on({})), ["Erika", JEFF, "William"])
        self.says("jeff", "I wave")
        self.says("jeff", "!go")
        self.assertEqual(len(self.prompts), 2)

    def test_edits_deletions_and_table_talk(self):
        self.begin()
        message = self.says("jeff", "I attack")
        gone = self.says("jeff", "I regret this")
        self.says("jeff", "(brb)")
        self.says("stranger", "I steal the boat")
        message["content"] = "I bow"
        self.discord.messages.remove(gone)
        self.says("jeff", "!go")
        self.assertIn("I bow", self.prompts[0])
        for text in ("I attack", "I regret this", "brb", "steal the boat"):
            self.assertNotIn(text, self.prompts[0])
        self.assertIn(message["id"], self.discord.ticks)

    def test_message_during_writing_counts_next_round(self):
        self.begin("jeff")
        def slow(*args):
            self.add("jeff", "Wait, I also grab the lantern")
            return scene()
        self.says("jeff", "I leave")
        self.game.ask = slow
        self.clock += 200
        self.game.tick()
        self.game.ask = self.ask
        self.later(3)
        self.assertIn("grab the lantern", self.prompts[0])

    def test_big_moment_stays_open_longer(self):
        self.begin()
        self.replies = [scene(big_moment=True)]
        self.says("jeff", "I open it")
        self.says("jeff", "!go")
        self.assertEqual(datetime.fromtimestamp(self.game.state["deadline"]), datetime(2026, 12, 27, 20, 0))

    def test_question_does_not_use_a_turn(self):
        self.begin()
        self.replies = [{"answer": "Moss."}]
        self.says("erika", "?what grows here")
        self.assertEqual(self.discord.posts, ["Moss."])
        self.assertEqual(self.game.actions_in(self.discord.messages), {})

    def test_character_can_only_be_taken_once(self):
        self.game.tick()
        self.says("jeff", "!play jeff")
        self.says("erika", "!play Jeff")
        self.assertIn("already has a player", self.discord.posts[-1])
        self.assertEqual(list(self.game.state["players"]), ["jeff"])


class WebsiteTurns(Table):
    def test_counts_as_the_players_turn(self):
        self.begin()
        self.game.played()["Erika"].update(missed=2, away=True)
        self.game.state["background"]["Erika"] = ["Dried some nettles."]
        message = self.website("Erika", "I pick the lock")
        self.assertIn(message["id"], self.discord.ticks)
        self.assertIn("Dried some nettles.", self.discord.posts[-1])
        self.assertEqual((self.game.played()["Erika"]["missed"], self.game.played()["Erika"]["away"]), (0, False))
        self.says("jeff", "!status")
        self.assertIn("**Acted:** Erika", self.discord.posts[-1])
        self.website("Jeff", "I hold the lamp")
        self.says("william", "I hum")
        self.website("Quinlan", "I become a heron")
        self.later(3)
        for text in ("I pick the lock", "I hold the lamp", "I become a heron"):
            self.assertIn(text, self.prompts[0])
        self.assertEqual(len(self.game.state["players"]), 5)

    def test_seat_from_the_website_can_be_taken_over(self):
        self.begin("jeff")
        self.website("Erika", "I pick the lock")
        self.website("Maegen", "I make tea")
        self.assertEqual(self.game.played()[MAEGEN]["mode"], "around")
        self.game.played()["Erika"]["mode"] = "around"
        self.says("erika", "!play Erika")
        self.assertIn("You are **Erika**", self.discord.posts[-1])
        self.assertEqual(set(self.game.state["players"]), {"jeff", "erika", "web:Maegen"})
        self.assertEqual(self.game.played()["Erika"]["mode"], "around", "keeps their setting")
        self.website("Erika", "and open the door")
        self.says("william", "!play Erika")
        self.assertIn("already has a player", self.discord.posts[-1])
        self.says("jeff", "!go")
        self.assertIn("I pick the lock", self.prompts[0])
        self.assertIn("and open the door", self.prompts[0])

    def test_question(self):
        self.begin()
        self.replies = [{"answer": "Moss."}]
        self.website("Erika", "? what grows here")
        self.assertEqual(self.discord.posts, ["Moss."])

    def test_other_webhooks_and_commands_are_ignored(self):
        self.begin("jeff")
        self.website("News", "I steal the boat")
        self.website("erika", "I steal the boat")
        self.website("Erika", "!play William")
        self.website("Jeff", "!away for good")
        self.assertEqual(list(self.game.state["players"]), ["jeff"])
        self.assertFalse(self.game.played()[JEFF]["away"])
        self.assertEqual((self.prompts, self.discord.posts), ([], []))


class Campaign(Table):
    def setUp(self):
        super().setUp()
        self.notes = {"always.md": "ALWAYS", "README.md": "RULES",
                      **{f"chapter-{n}.md": f"PLOT{n}" for n in range(3)}}
        self.game = self.new_game()

    def play_round(self, chapter):
        self.replies = [scene(chapter=chapter)]
        self.says("jeff", "I knock")
        self.says("jeff", "!go")
        return self.game.state["chapter"]

    def sent(self):
        return [word for word in ("ALWAYS", "RULES", "PLOT0", "PLOT1", "PLOT2") if word in self.prompts[-1]]

    def test_opens_from_the_notes(self):
        self.game.tick()
        self.says("jeff", "!play jeff")
        self.replies = [scene(chapter=1)]
        self.says("jeff", "!start")
        self.assertEqual(self.sent(), ["ALWAYS", "PLOT0"])
        self.assertIn("Open the current chapter", self.prompts[-1])
        self.assertNotIn("First settle the hidden truth", self.prompts[-1])
        self.assertEqual(self.game.state["chapter"], 0, "an opening can't end its own chapter")

    def test_chapters_move_one_at_a_time(self):
        self.begin()
        self.assertEqual([self.play_round(n) for n in (0, 2, -1, 1)], [0, 0, 0, 1])
        self.assertEqual(self.sent(), ["ALWAYS", "PLOT0"])
        self.assertIn("This is round 4 of the chapter.", self.prompts[-1])
        self.assertEqual([self.play_round(n) for n in (0, 1, 2)], [1, 1, 2])
        self.assertIn("This is round 3 of the chapter.", self.prompts[-1])
        self.assertEqual(self.sent(), ["ALWAYS", "PLOT1"])
        self.game = self.new_game()
        self.assertEqual([self.play_round(n) for n in (3, 2)], [2, 2])
        self.assertEqual(self.sent(), ["ALWAYS", "PLOT2"])

    def test_nothing_from_the_notes_is_saved_or_logged(self):
        self.begin()
        self.play_round(1)
        saved = "".join(p.read_text(encoding="utf-8") for p in self.data.rglob("*.json"))
        for place in (saved, "".join(self.logs), "".join(self.discord.posts)):
            self.assertNotIn("PLOT", place)

    def test_a_story_keeps_the_way_it_began(self):
        notes, self.notes = self.notes, {}
        self.game = self.new_game()
        self.begin()
        self.notes = notes
        self.game = self.new_game()
        self.play_round(1)
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.game.state["chapter"], 0)

    def test_a_campaign_does_not_run_without_its_notes(self):
        self.begin()
        self.notes = {}
        with self.assertRaises(NotesError):
            self.new_game()

    def test_loading(self):
        packed = self.data / "campaign.dat"
        self.assertEqual(load_notes("", packed), {})
        packed.write_text(scramble(json.dumps(self.notes)) + "\n", encoding="utf-8")
        self.assertEqual(load_notes("", packed), self.notes)
        folder = self.data / "notes"
        folder.mkdir()
        for name in ("always.md", "chapter-0.md"):
            (folder / name).write_text("Guivnŭ", encoding="utf-8")
        self.assertEqual(set(load_notes(str(folder), packed)), {"always.md", "chapter-0.md"})
        (folder / "always.md").unlink()
        for args in ((str(folder),), (str(self.data / "nowhere"),)):
            with self.assertRaises(NotesError):
                load_notes(*args)
        for bad in ("not scrambled!", scramble("[]"), scramble("{}"), "QUJD"):
            packed.write_text(bad, encoding="utf-8")
            with self.assertRaises(NotesError):
                load_notes("", packed)

    def test_the_supplied_file_is_kept_for_later_downloads(self):
        here, data = self.data / "program", self.data / "saved"
        here.mkdir()
        data.mkdir()
        (here / "campaign.dat").write_text(scramble(json.dumps(self.notes)), encoding="utf-8")
        with mock.patch.object(dm, "HERE", here), mock.patch.object(dm, "DATA", data):
            self.assertEqual(dm.campaign_notes(self.config), self.notes)
            (here / "campaign.dat").unlink()
            self.assertEqual(dm.campaign_notes(self.config), self.notes)


class FakeRepository:
    """Holds files in memory. The website's world.json is always there."""

    def __init__(self):
        world = {"bounds": {"north": 46, "south": 45, "west": -123, "east": -122},
                 "places": [{"id": "st-johns", "name": "St. Johns"}]}
        self.files, self.saves, self.error, self.tries = {WORLD: json.dumps(world)}, [], None, 0

    def read(self, path):
        self.tries += 1
        if self.error:
            raise self.error
        return "v1", self.files[path]

    def save(self, path, text, message, always=False):
        if self.error:
            raise self.error
        self.files[path] = text
        self.saves.append((path, message))


class Site(Table):
    def setUp(self):
        super().setUp()
        self.site, self.archive = FakeRepository(), FakeRepository()
        self.notes = {"always.md": "ALWAYS", "chapter-0.md": "PLOT0", "chapter-1.md": "PLOT1"}
        self.game = self.new_game()

    def play_round(self, **changes):
        self.replies = [scene(**changes)]
        self.says("jeff", "I knock")
        self.says("jeff", "!go")

    def test_follows_the_story(self):
        self.begin()
        self.assertEqual(self.site.tries, 0)
        albina = {"name": "Albina", "about": "Jeff Ironwood-Hunt mended it.", "lat": 45.5, "lon": -122.6}
        self.play_round(chapter_title="The bell", chapter_story="Jeff Ironwood-Hunt knocked.", places_found=[albina])
        self.play_round(chapter_title="The bell", chapter_story="They got in.", chapter=1,
                        places_found=[dict(albina, name="albina")])
        self.later(1)
        self.play_round(chapter_title="Upriver", chapter_story="They sailed.")
        self.assertEqual(len(self.site.saves), 3, "only when something changed")
        shown = json.loads(self.site.files[PROGRESS])
        self.assertEqual(shown["story"], [{"title": "The bell", "text": "They got in."},
                                          {"title": "Upriver", "text": "They sailed."}])
        self.assertEqual([(p["name"], p["about"]) for p in shown["places"]], [("Albina", "Jeff mended it.")])

    def test_record_is_private_and_lasting(self):
        self.begin()
        self.play_round(chapter_title="The bell", chapter_story="They got in.", secret_notes="The ferryman did it",
                        record=[{"kind": "choice", "text": "Spared the ferryman."}], chapter=1)
        self.play_round(chapter_title="Upriver", chapter_story="They sailed.", secret_notes="The ferryman did it",
                        record=[{"kind": "thread", "text": "Who rang the bell?"}])
        path = "records/portland-after-the-fall-2026-12-26-1200.md"
        text = self.archive.files[path]
        for part in ("They got in.", "They sailed.", "Spared the ferryman. (chapter 0, 2026-12-26)",
                     "Who rang the bell? (chapter 1", "The ferryman did it"):
            self.assertIn(part, text)
        self.assertNotIn("I knock", text, "no Discord messages")
        self.assertNotIn("ferryman", self.site.files[PROGRESS] + "".join(self.logs))
        self.assertEqual({p for p, _ in self.archive.saves}, {path})

    def test_trouble_never_holds_up_the_game(self):
        self.begin()
        self.site.error = GitHubError("GitHub answered 401", 401)
        self.play_round(scene="Onward.", chapter_story="They got in.")
        self.assertEqual(self.discord.posts[-1], "Onward.")
        self.later(5)
        self.assertEqual(self.site.tries, 1)
        self.assertEqual(len(self.archive.saves), 2, "one failing doesn't stop the other")
        self.site.error = None
        self.game = self.new_game()
        self.later(1)
        self.assertEqual(len(self.site.saves), 1, "caught up after a restart")

    def test_setup_step(self):
        config = dict(self.config)
        failures = [GitHubError("GitHub answered 403", 403), None, None]
        with mock.patch.object(dm, "DATA", self.data), mock.patch.object(dm.webbrowser, "open") as page, \
                mock.patch("builtins.input", return_value=""), mock.patch("builtins.print"), \
                mock.patch.object(dm.paste, "ask", side_effect=["wrong", "ghp_wrong", "key: github_pat_right"]), \
                mock.patch.object(Repository, "save", side_effect=failures), \
                mock.patch.object(Repository, "read", return_value=("v", FakeRepository().files[WORLD])):
            dm.setup_github(config, CAMPAIGN)
        self.assertEqual(config["github_key"], "github_pat_right")
        self.assertIn("contents=write", page.call_args[0][0])
        with mock.patch("builtins.input", return_value="n"), mock.patch("builtins.print"):
            dm.setup_github(config, CAMPAIGN)
        self.assertEqual(config["github_key"], "")

    def test_writes_one_file(self):
        world = {"bounds": {"north": 46, "south": 45, "west": -123, "east": -122},
                 "places": [{"id": "st-johns", "name": "St. Johns"}]}
        files, writes = {WORLD: json.dumps(world)}, []

        class Handler(BaseHTTPRequestHandler):
            def reply(self, status, body):
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def do_GET(self):
                path = self.path.split("/contents/")[1].split("?")[0]
                if path not in files:
                    return self.reply(404, {})
                content = base64.encodebytes(files[path].encode()).decode()
                self.reply(200, {"sha": f"v{len(writes)}", "content": content})

            def do_PUT(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                writes.append((self.path, body.get("sha")))
                files[PROGRESS] = base64.b64decode(body["content"]).decode()
                self.reply(200, {})

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        site = Repository("key", "o/r", api=f"http://127.0.0.1:{server.server_port}")
        places = [{"name": n, "about": "Guivnŭ", "lat": lat, "lon": -122.5}
                  for n, lat in (("St Johns", 45.5), ("The Bell Tower", 45.5), ("The Moon", 90))]
        story = [{"chapter": 0, "title": "One", "text": "Two"}]
        publish(site, story, places, {})
        publish(site, story, places, {})
        publish(site, [], [], {}, always=True)
        self.assertEqual(writes, [(f"/repos/o/r/contents/{PROGRESS}", None), (f"/repos/o/r/contents/{PROGRESS}", "v1")])
        publish(site, story, places, {})
        self.assertEqual(json.loads(files[PROGRESS]), {
            "story": [{"title": "One", "text": "Two"}], "visited": ["st-johns"],
            "places": [{"id": "the-bell-tower", "name": "The Bell Tower", "about": "Guivnŭ", "lat": 45.5, "lon": -122.5}]})
        self.assertEqual(len(writes), 3)


def sheet(secret=None, **words):
    return {"words": words, "secret": secret}


class Book(Table):
    """The whole story in full."""

    def setUp(self):
        super().setUp()
        self.library, self.book_folder = FakeRepository(), self.data / "Documents" / "The story"
        self.library.pictures = {}
        self.library.listing = lambda folder: [{"name": n, "size": len(b)} for n, b in self.library.pictures.items()]
        self.library.download = lambda path: self.library.pictures[path.removeprefix("art/")]
        self.game = self.new_game()

    def page(self, name):
        return self.library.files[f"{self.game.state['begun']}/{name}"]

    def date_saves(self):
        """Give the kept copies the pretend clock's date."""
        for path in (self.data / "saves").glob("*.json"):
            os.utime(path, (self.clock, self.clock))

    def close_round(self, **changes):
        self.replies.append(scene(**changes))
        self.says("jeff", "!go")
        self.game.tick()

    def play_a_little(self):
        self.replies = [scene(scene="A bell rings.")]
        keep = self.game.keep_book
        self.game.keep_book = lambda: (self.date_saves(), keep())
        self.begin("jeff", "erika")
        self.says("erika", "I climb\nthe crane, <@123>")
        self.replies = [{"answer": "Very old."}]
        self.says("jeff", "? how old is the bell")
        self.close_round(scene="The crane sways.", chapter_title="The Bell", chapter_story="It rang.",
                         background=[{"character": "Quinlan", "event": "Fed the crows."}],
                         journal=[{"character": "Erika", "title": "Bell", "text": "It hums."}], secret_notes="THE TWIST")

    def test_everything_is_written_down(self):
        self.play_a_little()
        chapter = self.page("chapter-00.md")
        order = ["# Chapter 0: The Bell", "## Round 1 · 2026-12-26", "A bell rings.", "> **Jeff asked:** how old is the bell",
                 "**The dungeon master answered:** Very old.", "> **Erika:** I climb\n> the crane, someone", "## Round 2",
                 "The crane sways.", "*Meanwhile, Quinlan:* Fed the crows.", "*Erika wrote down “Bell”:* It hums."]
        places = [chapter.find(part) for part in order]
        self.assertNotIn(-1, places)
        self.assertEqual(places, sorted(places))
        everything = self.page("everything/part-001.md")
        for part in ("**Erika** · 2026-12-26 12:00", "the crane, someone", "**Dungeon master**", "Very old.", "!start"):
            self.assertIn(part, everything)
        self.assertNotIn("What's missing", self.page("README.md"))
        self.assertNotIn("TWIST", "".join(self.library.files.values()))
        here = self.book_folder / self.game.state["begun"]
        self.assertEqual((here / "chapter-00.txt").read_text(encoding="utf-8"), chapter)
        self.assertIn("(chapter-00.txt)", (here / "Read me first.txt").read_text(encoding="utf-8"))

    def test_rounds_played_before_the_update_are_filled_in(self):
        self.play_a_little()
        before = self.page("chapter-00.md")
        for kept in self.data.glob("book-*.json"):
            kept.unlink()
        self.game = self.new_game()
        self.game.tick()
        self.assertEqual(self.game.book_files["chapter-00.md"], before)

    def test_rounds_from_before_the_play_page(self):
        old = {"begun": "x", "round": 2, "chapter": 0,
               "scenes": [{"actions": "", "scene": "One."}, {"actions": "Erika: I run / I hide", "scene": "Two."}]}
        story = book.new("x")
        book.absorb(story, old, NOON)
        self.assertEqual([story["rounds"][n]["scene"] for n in "12"], ["One.", "Two."])
        self.assertEqual(story["rounds"]["1"]["turns"], [["Erika", "I run / I hide"]])

    def test_says_plainly_what_is_missing(self):
        story = book.new("x")
        book.absorb(story, {"round": 3, "scenes": [{"actions": "", "scene": "Three."}]}, NOON)
        story["messages"] = {"1": ["Erika", "? who rang it"], "2": ["Jeff", "? and now"]}
        made = book.files(story, "T", ["and now"])
        self.assertIn("Round 1, 2 couldn't be recovered", made["README.md"])
        self.assertIn("- Erika: who rang it", made["README.md"])
        self.assertNotIn("and now", made["README.md"])

    def test_nothing_older_is_ever_dropped(self):
        self.play_a_little()
        for n in range(20):
            self.clock += 60
            self.says("erika", f"Step {n}")
            self.close_round(scene=f"Scene {n}.", chapter=0)
        self.assertGreater(20, len(self.game.state["rounds"]))
        for part in ("A bell rings.", "Scene 0.", "Scene 19.", "> **Erika:** Step 0"):
            self.assertIn(part, self.page("chapter-00.md"))
        self.assertIn("I climb", self.page("everything/part-001.md"))

    def test_a_new_chapter_starts_after_the_scene_that_ends_the_last(self):
        story = book.new("x")
        for number, chapter in ((1, 0), (2, 1), (3, 1)):
            book.absorb(story, {"round": number, "chapter": chapter, "scenes": [{"actions": "", "scene": f"S{number}"}]}, NOON)
        made = book.files(story, "T")
        self.assertIn("S2", made["chapter-00.md"])
        self.assertIn("S3", made["chapter-01.md"])

    def test_trouble_never_holds_up_the_game(self):
        self.library.error = GitHubError("GitHub answered 404", 404)
        self.book_folder.parent.write_text("in the way")
        self.game = self.new_game()
        self.play_a_little()
        self.assertEqual(self.game.state["round"], 2)
        self.assertTrue(any("full story wasn't written down" in line for line in self.logs))

    def test_pictures_come_to_this_computer(self):
        self.library.pictures = {f"{n}.png": b"x" * n for n in range(1, 6)}
        self.game.tick()
        self.game.tick()
        self.assertEqual(len(list((self.book_folder / "art").iterdir())), 5)


class Words(Table):
    """What players write about their characters on the website."""

    def setUp(self):
        super().setUp()
        self.site = FakeRepository()
        self.notes = {"always.md": "ALWAYS", "chapter-0.md": "PLOT0", "chapter-1.md": "PLOT1"}
        self.game = self.new_game()

    def portraits(self):
        return json.loads(self.site.files[PROGRESS]).get("portraits")

    def test_words_reach_scenes_and_secrets_only_scenes(self):
        self.begin()
        self.sheets = {"erika": sheet("Kylie is a spy", love="old maps"), "jeff": sheet("", fear="deep water")}
        self.replies = [scene(), {"answer": "Yes."}]
        self.later(6)
        self.prompts.clear()
        self.says("erika", "I knock")
        self.says("jeff", "!go")
        self.assertIn("old maps", self.prompts[0])
        self.assertIn("deep water", self.prompts[0])
        self.assertIn("Kylie is a spy", self.prompts[0])
        self.replies = [{"answer": "Yes."}]
        self.says("jeff", "? is it dark")
        self.assertIn("old maps", self.prompts[-1])
        self.assertNotIn("spy", self.prompts[-1])
        self.replies = [{"portraits": []}]
        self.later(6)
        saved = "".join(p.read_text(encoding="utf-8") for p in self.data.rglob("*.json"))
        for place in (saved, "".join(self.logs), "".join(self.discord.posts), "".join(self.prompts[1:])):
            self.assertNotIn("spy", place)

    def test_keeps_what_it_had(self):
        self.sheets = {"erika": sheet("Kylie is a spy", love="old maps")}
        self.game.tick()
        self.sheets = SheetsError("The website answered 500", 500)
        self.later(6)
        self.later(6)
        self.assertEqual(len([line for line in self.logs if "500" in line]), 1, "said once")
        self.assertEqual(self.game.state["words"]["Erika"], {"love": "old maps"})
        self.sheets = {"erika": sheet(love="new maps")}
        self.later(6)
        self.assertEqual(self.game.state["words"]["Erika"], {"love": "new maps"})
        self.assertIn("spy", self.game.scene_prompt({}, [], True), "a missing note isn't an empty one")
        self.sheets = {"erika": sheet("", love="new maps")}
        self.later(6)
        self.assertNotIn("spy", self.game.scene_prompt({}, [], True))

    def test_a_refused_key_still_reads_the_public_words(self):
        self.config["sheets_key"] = "old"

        def read(address, key=""):
            if key:
                raise SheetsError("The website answered 401", 401)
            return {"erika": sheet(love="old maps")}

        self.game.read_sheets = read
        self.game.tick()
        self.assertEqual(self.game.state["words"], {"Erika": {"love": "old maps"}})
        self.assertIn("Setup.bat", self.logs[-1])

    def test_portrait_waits_for_the_player_to_finish(self):
        self.sheets = {"jeff": sheet("Spy", love="ferries")}
        self.game.tick()
        self.later(3)
        self.assertEqual(self.prompts, [])
        self.replies = [{"portraits": [
            {"character": JEFF, "text": "You are Jeff Ironwood-Hunt."}, {"character": "Erika", "text": "Not asked for."}]}]
        self.later(3)
        self.assertEqual(self.portraits(), {"jeff": "You are Jeff."})
        for private in ("Spy", "ALWAYS", "PLOT0"):
            self.assertNotIn(private, self.prompts[0])
        self.later(60)
        self.assertEqual(len(self.prompts), 1, "only when the words change")

    def test_portraits_follow_the_story(self):
        self.begin("jeff", "erika")
        self.replies = [scene(chapter=1, chapter_story="They got in.", secret_notes="FERRYMAN"),
                        {"portraits": [{"character": "Erika", "text": "You opened the door."}]}]
        self.says("erika", "I knock")
        self.says("jeff", "!go")
        self.assertEqual(self.portraits(), {"erika": "You opened the door."})
        self.assertIn("They got in.", self.prompts[-1])
        self.assertNotIn("FERRYMAN", self.prompts[-1])
        self.later(60)
        self.assertEqual(len(self.prompts), 2)

    def test_portrait_follows_a_changed_profile(self):
        self.sheets = {"quinlan": sheet(love="ferries")}
        self.game.tick()
        self.replies = [{"portraits": [{"character": "Quinlan", "text": "You have a cat."}]},
                        {"portraits": [{"character": "Quinlan", "text": "You travel light."}]}]
        self.later(6)
        self.game = self.new_game()
        self.later(6)
        self.assertEqual(self.portraits(), {"quinlan": "You have a cat."})
        self.game.characters = dict(PARTY, Quinlan="# Quinlan\n\nNo cat.")
        self.later(6)
        self.assertEqual(self.portraits(), {"quinlan": "You travel light."})
        self.later(60)
        self.assertEqual(len(self.prompts), 2)

    def test_portraits_never_get_in_the_way(self):
        self.begin()
        self.sheets = {"erika": sheet(love="old maps")}
        self.later(6)
        self.replies = [ClaudeError("Claude took too long to answer")]
        self.later(6)
        self.assertEqual(self.discord.posts, [], "nobody is told")
        self.replies = [scene(scene="Onward.")]
        self.says("erika", "I knock")
        self.says("jeff", "!go")
        self.assertEqual(self.discord.posts[-1], "Onward.")
        self.game.state["calls"] = [self.clock] * 12
        count = len(self.prompts)
        self.later(90)
        self.assertEqual(len(self.prompts), count, "leaves half the day's calls for the story")

    def test_setup_step(self):
        config = dict(self.config)
        with mock.patch("builtins.input", return_value=""), mock.patch("builtins.print") as shown:
            dm.setup_sheets(config, CAMPAIGN)
            key = config["sheets_key"]
            self.assertGreater(len(key), 40)
            self.assertIn(key, str(shown.call_args_list))
            shown.reset_mock()
            dm.setup_sheets(config, CAMPAIGN)
            self.assertNotIn(key, str(shown.call_args_list))
        self.assertEqual(config["sheets_key"], key)

    def test_reading_over_http(self):
        seen, replies = [], [
            (200, {"sheets": {"erika": {"words": {"love": " maps ", "fear": "", "other": "x", "hope": 5},
                                        "secret": "s" * 3000, "updated": 1}, "jeff": {"words": {}}}}),
            (401, {}), (200, []),
        ]

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path, self.headers["Authorization"]))
                status, body = replies[len(seen) - 1]
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}"
        self.assertEqual(sheets.read(address, "k"), {"erika": sheet("s" * 2000, love="maps"), "jeff": sheet()})
        with self.assertRaises(SheetsError) as caught:
            sheets.read(address)
        self.assertEqual(caught.exception.status, 401)
        with self.assertRaises(SheetsError):
            sheets.read(address)
        self.assertEqual(seen[:2], [("/api/sheets", "Bearer k"), ("/api/sheets", None)])


class Background(unittest.TestCase):
    def setUp(self):
        free = background.socket.socket()
        free.bind(("127.0.0.1", 0))
        self.port = free.getsockname()[1]
        free.close()

    def test_one_copy_that_answers(self):
        self.assertIsNone(background.ask("status", self.port))
        lock = background.Lock(self.port)
        self.addCleanup(lock.release)
        with self.assertRaises(background.AlreadyRunning):
            background.Lock(self.port)
        ended = threading.Event()
        with mock.patch.object(background, "SECONDS_TO_FINISH", 0):
            lock.answer(stopped=ended.set)
            lock.status = "It is well."
            self.assertEqual(background.ask("status", self.port), "It is well.")
            self.assertFalse(lock.stopping.is_set())
            background.ask("stop", self.port)
            self.assertTrue(ended.wait(5), "ends even in the middle of a scene")
        self.assertTrue(lock.stopping.is_set())

    def test_starting_and_stopping_for_real(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.json"
            nowhere = "http://127.0.0.1:1"  # so Discord can't be reached
            environment = dict(os.environ, PORTLAND_DM_DATA=folder, PORTLAND_DM_PORT=str(self.port),
                               HTTPS_PROXY=nowhere, https_proxy=nowhere)

            def program(word):
                return subprocess.run([sys.executable, str(Path(dm.__file__)), word], env=environment,
                                      capture_output=True, text=True, timeout=60)

            self.assertIn("Run Setup.bat first", program("start").stderr)
            config.write_text(json.dumps({"token": "t", "channel_id": "1"}))
            try:
                for _ in range(2):
                    self.assertIn("running in the background", program("start").stdout)
                log = (Path(folder) / "log.txt").read_text(encoding="utf-8")
                self.assertEqual(log.count("is watching Discord"), 1, "only one copy")
            finally:
                stopped = program("stop").stdout
            self.assertIn("It has stopped", stopped)
            self.assertIn("wasn't running", program("stop").stdout)


class DiscordSetup(unittest.TestCase):
    def test_token_can_be_tried_again_and_is_saved_at_once(self):
        good = "M" * 26 + ".Gabcde." + "x" * 38
        old = good.replace("M", "N")
        asked = []

        def call(discord, method, path, body=None):
            asked.append(discord.token)
            if discord.token == old:
                raise DiscordError("Discord answered 401", 401)
            if len(asked) == 2:
                raise DiscordError("Could not reach Discord (URLError)")
            return {"id": "7", "username": "DM"}

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(dm, "CONFIG_FILE", Path(folder) / "config.json"), \
                mock.patch.object(Discord, "call", call), \
                mock.patch.object(Discord, "can_read_messages", side_effect=KeyboardInterrupt), \
                mock.patch.object(dm.paste, "ask", side_effect=["", "123456", old, f"Token\n{good}\nCopy"]), \
                mock.patch("builtins.input", return_value=""), mock.patch("builtins.print") as shown:
            with self.assertRaises(KeyboardInterrupt):
                dm.setup_discord({}, {})
            self.assertEqual(json.loads(dm.CONFIG_FILE.read_text())["token"], good)
        self.assertEqual(asked, [old, good, good])
        self.assertNotIn(good, str(shown.call_args_list))


@unittest.skipUnless(os.name == "nt", "needs a Windows console")
class PasteOnWindows(unittest.TestCase):
    def paste(self, typed, clipboard=""):
        """What paste.ask gets, and what is left for the next question, in a real console window."""
        here = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as folder:
            heard = Path(folder) / "heard.json"
            child = (
                "import json, msvcrt, paste, sys, time\n"
                "text = paste.ask('Token: ')\n"
                "time.sleep(1)\n"
                "json.dump([text, msvcrt.kbhit()], open(sys.argv[1], 'w'))\n"
            )
            if clipboard:
                subprocess.run(["clip"], input=clipboard, text=True, check=True)
            window = subprocess.Popen([sys.executable, "-c", child, str(heard)], cwd=here,
                                      creationflags=subprocess.CREATE_NEW_CONSOLE)
            try:
                typing = subprocess.run(
                    [sys.executable, str(here / "type_into_window.py"), str(window.pid), typed],
                    capture_output=True, text=True, creationflags=subprocess.DETACHED_PROCESS)
                self.assertEqual(typing.returncode, 0, typing.stderr)
                window.wait(30)
            finally:
                window.kill()
            return json.loads(heard.read_text())

    def test_several_lines(self):
        self.assertEqual(self.paste("abc\r\ndef\r\n\r\n"), ["abc\n\ndef", False])

    def test_ctrl_v(self):
        self.assertEqual(self.paste("\x16\r", clipboard="from the clipboard"), ["from the clipboard", False])


def stat(character, name, change, why=""):
    return {"character": character, "stat": name, "change": change, "why": why}


def thing(character, item, carried=True, note="", why=""):
    return {"character": character, "item": item, "note": note, "carried": carried, "why": why}


class StatsAndPacks(Table):
    def changes(self, stats=(), packs=(), user="erika"):
        """Close a round in which only one person acted, with these changes."""
        self.replies = [scene(stat_changes=list(stats), pack_changes=list(packs))]
        self.says(user, "I act")
        self.discord.posts.clear()
        self.says(user, "!go")
        self.assertEqual(self.replies, [])
        return self.discord.posts[1:]

    def test_the_story_changes_them(self):
        self.begin()
        said = self.changes(
            [stat("Erika", "spirit", -2, "the cold river"), stat("Erika", "sparks", 9), stat("", "hearth", 1, "soup"),
             stat("Erika", "luck", 1), stat("Nobody", "spirit", 1)],
            [thing("Erika", "Brass key", note="Warm"), thing("Erika", "mortar and pestle", False),
             thing("Erika", "Charms and talismans", note="One is humming"), thing("Erika", "Never had it", False)])
        self.assertEqual(said, [
            "**Erika:** Spirit 5 → 3 (the cold river), Sparks 1 → 3, now has Brass key, no longer has Mortar and pestle\n"
            "**Everyone:** Hearth 3 → 4 (soup)"])
        self.game = self.new_game()  # as after a restart
        self.discord.posts.clear()
        self.says("erika", "!sheet")
        sheet_text = self.discord.posts[-1]
        for part in ("Spirit ●●●○○ 3/5", "- Brass key: Warm", "- Charms and talismans: One is humming", "4/10"):
            self.assertIn(part, sheet_text)
        self.assertNotIn("Mortar", sheet_text)
        self.assertIn('"spirit": 3', self.game.scene_prompt({}, [], False))

    def test_nobody_loses_anything_while_away(self):
        self.begin()
        said = self.changes([stat("William", "spirit", -1), stat("Maegen", "sparks", 1)],
                            [thing("William", "Mandolin", False), thing("Maegen", "Lantern")])
        self.assertEqual(said, ["**Maegen:** Sparks 1 → 2, now has Lantern"])

    def test_numbers_stay_in_range_and_quiet_scenes_say_nothing(self):
        self.begin()
        self.assertEqual(self.changes([stat("Erika", "spirit", 3)], [thing("Erika", "Herbal satchel")]), [])
        self.changes([stat("Erika", "spirit", -40)])
        self.assertEqual(self.changes([stat("Erika", "spirit", -1)]), [])
        self.says("erika", "!sheet")
        self.assertIn("○○○○○ 0/5", self.discord.posts[-1])

    def test_anyone_can_look(self):
        self.game.tick()
        self.says("visitor", "!party")
        for name in ("Jeff", "Erika", "William", "Quinlan", "Maegen"):
            self.assertIn(f"**{name}** · Spirit 5/5 · Sparks 1/3 · Pack: ", self.discord.posts[-1])
        self.says("visitor", "!inventory quin")
        self.assertIn("- Grapevine staff: Wrapped in vines", self.discord.posts[-1])
        self.says("visitor", "!sheet bob")
        self.assertIn("!party", self.discord.posts[-1])

    def test_website_gets_them_before_the_story_starts(self):
        self.config["sheets_key"] = "k"
        self.game.tick()
        now = self.shown[-1]
        self.assertEqual(sorted(now["party"]), ["erika", "jeff", "maegen", "quinlan", "william"])
        self.assertEqual(now["party"]["maegen"], {"spirit": 5, "sparks": 1, "pack": CAMPAIGN["packs"]["Maegen"], "last": {}})
        self.assertEqual([(s["id"], s["name"], s["max"]) for s in now["stats"]], [("spirit", "Spirit", 5), ("sparks", "Sparks", 3)])
        self.assertEqual((now["shared"][0]["name"], now["shared"][0]["value"], now["shared"][0]["max"]), ("Hearth", 3, 10))
        self.assertNotIn("guide", json.dumps(now))

    def test_why_each_last_changed(self):
        self.config["sheets_key"] = "k"
        self.begin()
        self.changes([stat("Erika", "spirit", -2, "the cold river"), stat("Erika", "spirit", 1, "Jeff's blanket"),
                      stat("", "hearth", 1, "soup (two pots)"), stat("Erika", "sparks", 1, "a joke")],
                     [thing("Erika", "Brass key", why="under the crane"), thing("Erika", "Herbal satchel", note="Wet", why="the river"),
                      thing("Erika", "Mortar and pestle", False, why="sank")])
        said = self.changes([stat("Erika", "sparks", 0, "nothing"), stat("Erika", "spirit", 9, "breakfast")])
        self.assertEqual(said, ["**Erika:** Spirit 4 → 5 (breakfast)"])
        now = self.shown[-1]
        self.assertEqual(now["party"]["erika"]["last"], {
            "spirit": {"change": 1, "why": "breakfast", "round": 3}, "sparks": {"change": 1, "why": "a joke", "round": 2},
            "pack": {"round": 2, "changes": [
                {"name": "Brass key", "change": "gained", "why": "under the crane"},
                {"name": "Mortar and pestle", "change": "lost", "why": "sank"},
                {"name": "Herbal satchel", "change": "changed", "why": "the river"}]}})
        self.assertEqual(now["shared"][0]["last"], {"change": 1, "why": "soup (two pots)", "round": 2})
        self.assertEqual([r["number"] for r in now["rounds"]], [1, 2, 3])
        self.says("erika", "!sheet")
        self.assertIn("5/5  *How much you have left in you*\n-# Last change: +1, breakfast\n", self.discord.posts[-1])

    def test_an_older_game_finds_its_reasons(self):
        self.config["sheets_key"] = "k"
        self.begin()
        self.replies = [scene(scene="The dock floods.\n\n" + "It is cold. " * 200, stat_changes=[
            stat("Erika", "spirit", -2, "the cold, wet river (again)"), stat("Erika", "sparks", 1), stat("", "hearth", 1, "soup")])]
        self.says("erika", "I act")
        self.says("erika", "!go")
        kept = [self.shown[-1]["party"]["erika"]["last"], self.shown[-1]["shared"][0]["last"]]
        self.assertEqual(kept[0]["spirit"], {"change": -2, "why": "the cold, wet river (again)", "round": 2})
        self.says("jeff", "**Erika:** Spirit 5 → 0 (a player typed this)")
        file = self.data / "state.json"
        old = json.loads(file.read_text(encoding="utf-8"))
        del old["reasons_kept"], old["shared_last"], old["sheets"]["Erika"]["last"]
        file.write_text(json.dumps(old), encoding="utf-8")
        self.game = self.new_game()
        self.game.tick()
        self.assertEqual([self.shown[-1]["party"]["erika"]["last"], self.shown[-1]["shared"][0]["last"]], kept)
        with mock.patch.object(stats, "recall", side_effect=AssertionError("once is enough")):
            self.game = self.new_game()
            self.game.tick()

    def test_new_starting_things_reach_a_game_under_way(self):
        def names(who):
            return [i["name"] for i in self.game_pack(who)]

        packs = CAMPAIGN["packs"]
        first = [i["name"] for i in packs["Erika"][:7]]
        self.game.campaign = dict(CAMPAIGN, packs={"Erika": packs["Erika"][:7]})
        self.begin()
        self.changes([], [thing("Erika", "Mortar and pestle", False), thing("Maegen", "Lantern", note="Lit")])
        self.game.campaign = CAMPAIGN
        for first_version in (False, True):
            if first_version:
                for saved in self.game.state["sheets"].values():
                    saved.pop("given")
            first_left = [n for n in first if n != "Mortar and pestle"]
            self.assertEqual(sorted(names("Erika")), sorted(first_left + [i["name"] for i in packs["Erika"][7:]]))
            self.assertEqual(names("Maegen"), [i["name"] for i in packs["Maegen"]] + ["Lantern"])
        self.changes([], [thing("Maegen", "Tool apron", False)], user="maegen")
        self.assertNotIn("Tool apron", names("Maegen"))
        self.assertIn("The Homecoming Kettle", names("Maegen"))
        self.game.state["sheets"][JEFF] = {"pack": [{"name": "waxed rain cloak", "note": "Torn"}], "given": []}
        self.assertEqual(len(names(JEFF)), len(packs["Jeff"]), "no doubles")

    def game_pack(self, who):
        return stats.sheet(self.game.state, self.game.campaign, who)["pack"]

    def test_an_older_save_and_a_campaign_without_stats(self):
        self.begin()
        file = self.data / "state.json"
        old = json.loads(file.read_text(encoding="utf-8"))
        del old["sheets"], old["shared"]
        file.write_text(json.dumps(old), encoding="utf-8")
        self.game = self.new_game()
        self.assertEqual(self.changes([stat("Erika", "spirit", -1)]), ["**Erika:** Spirit 5 → 4"])
        plain = {k: v for k, v in CAMPAIGN.items() if k not in ("stats", "shared", "packs")}
        self.game.campaign = plain
        self.assertEqual(self.changes([stat("Erika", "spirit", -1)], [thing("Erika", "Rope")]), ["**Erika:** now has Rope"])
        self.says("erika", "!sheet")
        self.assertIn("- Rope", self.discord.posts[-1])


def said(n, to, who, emoji="", text="", gone=False):
    return {"n": n, "to": to, "who": who, "emoji": emoji, "text": text, "gone": gone}


class Journals(Table):
    """What characters write down in the story."""

    def setUp(self):
        super().setUp()
        self.config["sheets_key"] = "k"

    def write(self, *notes):
        self.replies = [scene(journal=[dict(zip(("character", "title", "text"), n)) for n in notes])]
        self.says("erika", "I write it down")
        self.discord.posts.clear()
        self.says("erika", "!go")
        return self.discord.posts[1:]

    def test_what_a_character_writes_down_is_kept(self):
        self.begin()
        self.assertEqual(self.write(("Erika", " Ferry  times ", "Last boat at dusk."), ("Nobody", "x", "y"), ("Erika", "", " ")),
                         ["📓 **Erika** wrote down *Ferry times*."])
        kept = {"id": 1, "round": 2, "title": "Ferry times", "text": "Last boat at dusk."}
        self.game = self.new_game()
        self.game.tick()
        self.assertEqual(self.shown[-1]["journal"], {"erika": [kept]})
        self.assertIn("Last boat at dusk.", self.game.scene_prompt({}, [], False))
        self.assertEqual(self.write(("Erika", "Again", "last boat at dusk.")), [], "not saved twice")
        for asked in ("!notes", "!notes Erika"):
            self.says("erika", asked)
            self.assertIn("**Ferry times**\nLast boat at dusk.", self.discord.posts[-1])
        self.says("erika", "!notes William")
        self.assertIn("William hasn't written anything down yet", self.discord.posts[-1])
        self.says("visitor", "!notes")
        self.assertIn("Whose notes?", self.discord.posts[-1])

    def test_long_journals(self):
        self.begin()
        self.write(*(("Erika", f"Note {n}", f"Text {n} " + "x" * 600) for n in range(1, 106)))
        journal = self.shown[-1]["journal"]["erika"]
        self.assertEqual((len(journal), journal[0]["id"], journal[-1]["id"], len(journal[0]["text"])), (60, 46, 105, 500))
        self.assertEqual(len(self.game.state["journals"]["Erika"]), 105)
        self.assertNotIn("Text 90 ", self.game.scene_prompt({}, [], False))
        self.assertIn("Text 91 ", self.game.scene_prompt({}, [], False))


class Talking(Table):
    """Reactions and replies between players."""

    def setUp(self):
        super().setUp()
        self.config["sheets_key"] = "k"

    def reply(self, user, text, above):
        message = self.add(user, text)
        message.update(type=19, referenced_message=above)
        self.game.tick()
        return message

    def talk(self):
        return self.shown[-1]["talk"]

    def test_a_reply_in_discord_is_chat(self):
        self.begin("jeff", "erika")
        turn = self.says("erika", "I climb the crane")
        chat = self.reply("jeff", "Mind the rust!", turn)
        more = self.reply("erika", "You mind it", chat)
        self.assertEqual([a[0] for a in self.discord.added], [chat["id"], more["id"]])
        self.assertEqual(self.talk(), {turn["id"]: {"reactions": [], "replies": [
            {"who": "jeff", "text": "Mind the rust!"}, {"who": "erika", "text": "You mind it"}]}})
        self.assertEqual(self.shown[-1]["waiting"], ["jeff"])
        self.game = self.new_game()  # as after a restart
        self.later(60)
        self.assertEqual(self.prompts, [], "still waiting for Jeff")
        self.says("jeff", "!go")
        self.assertIn("I climb the crane", self.prompts[-1])
        self.assertNotIn("Mind the rust", self.prompts[-1])
        self.assertNotIn("You mind it", self.prompts[-1])
        late = self.reply("jeff", "Told you", turn)
        chat["content"] = "Mind the gap!"
        self.discord.messages.remove(more)
        self.game.tick()
        self.assertEqual([r["text"] for r in self.talk()[turn["id"]]["replies"]], ["Mind the gap!", "Told you"])
        self.assertNotIn(late["id"], self.discord.ticks)

    def test_replies_that_are_still_turns(self):
        self.begin("jeff", "erika")
        opening = self.discord.messages[-1]
        first = self.says("erika", "I climb")
        self.reply("erika", "and wave", first)
        self.reply("jeff", "I follow", opening)
        self.assertEqual([t["text"] for t in self.shown[-1]["rounds"][-1]["turns"]], ["I climb", "and wave", "I follow"])
        self.replies = [{"answer": "Very."}]
        self.reply("jeff", "? is it high", first)
        self.assertIn("is it high", self.prompts[-1])
        self.reply("visitor", "hello", first)
        self.assertIn("Welcome!", self.discord.posts[-1])

    def test_an_update_keeps_turns_already_taken(self):
        self.begin("jeff", "erika")
        turn = self.says("erika", "I climb")
        reply = self.says("jeff", "I hold the ladder")
        reply.update(type=19, referenced_message=turn)
        self.game.tick()
        self.assertEqual(len(self.shown[-1]["rounds"][-1]["turns"]), 2)

    def test_reactions_in_discord(self):
        self.begin("jeff", "erika")
        turn = self.says("erika", "I climb")
        turn["reactions"] = [
            {"emoji": {"id": None, "name": "😂"}, "count": 3, "me": True},
            {"emoji": {"id": None, "name": TICK}, "count": 1, "me": True},
            {"emoji": {"id": "5", "name": "family"}, "count": 1},
            {"emoji": {"id": None, "name": "👍"}, "count": 1, "me": True}]
        self.discord.who[turn["id"], "😂"] = ["bot", "jeff", "stranger"]
        self.game.tick()
        self.game.tick()
        self.assertEqual(self.talk(), {turn["id"]: {"reactions": [{"emoji": "😂", "who": ["jeff"]}], "replies": []}})
        self.assertEqual(self.discord.asked_who, 1, "asked only when the count changes")
        del turn["reactions"]
        self.game.tick()
        self.assertEqual(self.talk(), {})

    def test_the_websites_side(self):
        self.begin("jeff", "erika")
        turn = self.says("erika", "I climb")
        number = turn["id"]
        self.site_talk = [
            said(1, number, "quinlan", "😂"), said(2, number, "jeff", "😂"), said(3, number, "quinlan", text="Ha!"),
            said(4, number, "nobody", "👍"), said(5, "../9", "jeff", "👍"), said(6, number, "jeff", TICK)]
        self.game.tick()
        self.game = self.new_game()
        self.game.tick()
        self.assertEqual(set(self.discord.added), {(number, "😂")})
        self.assertEqual((self.discord.posts, self.discord.replied_to[-1]), (["💬 **Quinlan:** Ha!"], number))
        self.assertEqual(self.talk(), {}, "the website has its own already")
        self.discord.added = [(number, "😂")]
        self.site_talk.append(said(7, number, "quinlan", "😂", gone=True))
        self.game.tick()
        self.assertEqual(len(self.discord.added), 1, "Jeff's is still there")
        self.site_talk.append(said(8, number, "jeff", "😂", gone=True))
        self.game.tick()
        self.assertEqual(self.discord.added, [])
        self.reply("jeff", "Good one", self.discord.messages[-1])
        self.assertEqual(self.talk()[number]["replies"], [{"who": "jeff", "text": "Good one"}])
        self.assertEqual(self.shown[-1]["waiting"], ["jeff"])

    def edit(self, message, text):
        message["content"] = text
        when = datetime.fromtimestamp(self.clock, timezone.utc)
        message["edited_timestamp"] = when.isoformat(timespec="microseconds")
        self.game.tick()

    def test_fixing_a_turn(self):
        self.begin("jeff", "erika")
        turn = self.says("erika", "I climb the crate")
        self.says("jeff", "I wait below")
        self.clock += 110
        self.edit(turn, "I climb the crane")
        self.clock += 60
        self.game.tick()
        self.assertEqual(self.prompts, [], "a little longer, in case there's more to fix")
        shown = self.shown[-1]["rounds"][-1]["turns"][0]
        self.assertEqual((shown["text"], shown["web"]), ("I climb the crane", False), "the website can't edit this one")
        self.later(1.1)
        self.assertIn("I climb the crane", self.prompts[0])
        self.assertNotIn("crate", self.prompts[0])
        self.assertEqual(self.discord.added, [])
        self.edit(turn, "I climb the cranes")
        self.game = self.new_game()
        self.game.tick()
        self.assertEqual(self.discord.added, [(turn["id"], "⌛")], "too late, and said once")
        self.assertEqual(self.shown[-1]["rounds"][0]["turns"][0]["text"], "I climb the crane")

    def test_problems_never_hold_up_the_game(self):
        self.begin("jeff", "erika")
        self.site_talk = SheetsError("The website answered 404", 404)
        self.says("erika", "I climb")
        self.assertEqual([line for line in self.logs if "Reactions" in line], [])
        self.site_talk = SheetsError("The website answered 500", 500)
        self.later(6)
        self.later(6)
        self.assertEqual(len([line for line in self.logs if "Reactions" in line]), 1)
        self.says("jeff", "I follow")
        self.later(3)
        self.assertEqual(len(self.prompts), 1)

    def test_over_http(self):
        seen, answers = [], []

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                seen.append((self.command, self.path, self.headers["Authorization"], json.loads(body) if body else None))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(answers.pop(0)).encode())

            do_GET = do_PUT = do_POST = do_DELETE = answer

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}"
        two, one = said(2, "7", "jeff", "👍"), said(1, "7", "erika", text="Ha!")
        answers += [{"talk": [two, one]}, {"nothing": 1}, [{"id": "5"}], None, None, {"id": "8"}]
        self.assertEqual(talk.read(address, "k", 0), [one, two])
        with self.assertRaises(SheetsError):
            talk.read(address, "k", 2)
        discord = Discord("t", api=address)
        self.assertEqual(discord.reactors("1", "7", "👍"), ["5"])
        discord.react("1", "7", "../x")
        discord.unreact("1", "7", "👍")
        discord.post("1", "Ha!", "talk-1", reply_to="7")
        thumb = "/channels/1/messages/7/reactions/%F0%9F%91%8D"
        self.assertEqual([s[:3] for s in seen], [
            ("GET", "/api/talk?after=0", "Bearer k"), ("GET", "/api/talk?after=2", "Bearer k"),
            ("GET", thumb + "?limit=100", "Bot t"), ("PUT", "/channels/1/messages/7/reactions/..%2Fx/@me", "Bot t"),
            ("DELETE", thumb + "/@me", "Bot t"), ("POST", "/channels/1/messages", "Bot t")])
        self.assertEqual(seen[-1][3]["message_reference"], {"message_id": "7", "fail_if_not_exists": False})


class PartyTable(Table):
    """The website's party table and the table talk channel."""

    def setUp(self):
        super().setUp()
        self.config["sheets_key"] = "k"
        self.discord.siblings["table-talk"] = "3"
        self.begin("jeff", "erika")

    def on_site(self, chat=(), notes=()):
        self.site_party = {kind: [{"id": n, "who": who, "text": text, "at": int(self.clock) - age}
                                  for n, who, text, age in given] for kind, given in (("chat", chat), ("notes", notes))}
        self.game.tick()
        return [m["content"] for m in self.discord.table_talk]

    def test_from_the_website(self):
        rope, note = (3, "erika", "Who has the rope?", 5), (1, "jeff", "The bell hums.", 5)
        both = ["**Erika:** Who has the rope?", "📌 **Jeff** shared a note:\nThe bell hums."]
        self.assertEqual(self.on_site([(2, "erika", "Last week", 9 * 86400), rope, (4, "nobody", "Hi", 5)], [note]), both)
        self.game = self.new_game()
        self.assertEqual(self.on_site([rope], [note]), both, "not said twice after a restart")
        self.assertEqual(self.on_site([(3, "erika", "Who has rope?", 5)], [])[:1], ["**Erika:** Who has rope?"])
        self.assertEqual(self.on_site(), [], "deleted, or no longer shared")
        self.assertEqual(self.on_site([], [note]), both[1:], "shared again")
        self.assertEqual(len(self.on_site([(9, "jeff", "x" * 5000, 0)])[-1]), 1901)
        self.assertEqual(self.shown[-1]["chat"], [], "the website has its own already")
        self.assertEqual(self.prompts, [])
        self.assertNotIn("rope", self.game.scene_prompt({}, [], False))

    def test_from_discord(self):
        def typed(user, text, **more):
            self.discord.table_talk.append({**self.message(user, text), **more})
            self.game.tick()
            return self.discord.table_talk[-1]

        first = typed("jeff", "Ask <@erika>, <@123> <:raccoon:99>")
        typed("visitor", "Who am I?")
        typed("erika", "", attachments=[{}])
        typed("erika", "joined", type=7)
        self.assertEqual(self.shown[-1]["chat"], [
            {"id": first["id"], "who": "jeff", "text": "Ask <@erika>, @someone :raccoon:", "at": int(self.clock)}])
        first["content"] = "Never mind"
        self.game.tick()
        self.assertEqual(self.shown[-1]["chat"][0]["text"], "Never mind")
        self.discord.table_talk.remove(first)
        self.game.tick()
        self.assertEqual(self.shown[-1]["chat"], [])
        self.assertEqual(self.shown[-1]["rounds"][-1]["turns"], [])

    def test_trouble_never_spreads(self):
        lots = [(n, "erika", f"Line {n}", 5) for n in range(1, 121)]
        self.assertEqual(len(self.on_site(lots[:100])), 100)
        self.assertEqual(len(self.on_site(lots[20:])), 120, "scrolled off the website's list, not deleted")
        self.assertEqual(len(self.on_site(lots[19:119])), 119, "one deleted, and an older one back in the list")
        self.assertEqual(len(self.on_site()), 119, "an empty website doesn't wipe the channel")
        self.discord.table_talk.clear()
        self.site_party = SheetsError("The website answered 404", 404)
        self.game.tick()
        self.later(6)
        self.assertEqual(self.logs[-1:], [line for line in self.logs[-1:] if "party table" not in line])
        self.discord.siblings.clear()
        self.game = self.new_game()
        self.game.tick()
        self.assertNotIn("chat", self.shown[-1])

    def test_someone_deleted_the_programs_post(self):
        self.on_site([(1, "erika", "Hello", 5)])
        self.discord.table_talk.clear()
        self.assertEqual(self.on_site([(1, "erika", "Hello!", 5)]), [])
        self.assertEqual(self.on_site([(2, "erika", "Again", 5)]), ["**Erika:** Again"])

    def test_over_http(self):
        with mock.patch.object(talk, "fetch", return_value={"chat": [{"id": 1, "who": "jeff", "text": " Hi ", "at": 5}], "notes": []}):
            self.assertEqual(party_table.read("a", "k"), {"chat": [{"id": 1, "who": "jeff", "text": "Hi", "at": 5}], "notes": []})
        for bad in ([], {"chat": []}, {"chat": [{"id": 1}], "notes": []}):
            with mock.patch.object(talk, "fetch", return_value=bad), self.assertRaises(SheetsError):
                party_table.read("a", "k")
        asked = []

        def call(discord, method, path, body=None):
            asked.append((method, path))
            return {"guild_id": "7"} if path == "/channels/1" else [
                {"id": "5", "type": 2, "name": "table-talk"}, {"id": "2", "type": 0, "name": "table-talk"}]

        with mock.patch.object(Discord, "call", call):
            discord = Discord("t")
            self.assertEqual(discord.sibling("1", "table-talk"), "2")
            self.assertEqual([m["id"] for m in discord.recent("2", 50)], ["2", "5"])
            discord.edit("2", "8", "x")
            discord.delete("2", "8")
        self.assertEqual(asked, [("GET", "/channels/1"), ("GET", "/guilds/7/channels"), ("GET", "/channels/2/messages?limit=50"),
                                 ("PATCH", "/channels/2/messages/8"), ("DELETE", "/channels/2/messages/8")])


def mark(kind, name, x, y, icon="", w=1, h=1):
    return {"kind": kind, "name": name, "x": x, "y": y, "icon": icon, "w": w, "h": h}


def drawn_map(name, things, ground=("gggggwwww",) * 7, feet=5, same=False, details=(), gone=()):
    return {"name": name, "same_place": same, "feet": feet, "ground": list(ground), "details": list(details),
            "gone": list(gone), "things": things}


class Maps(Table):
    LANDING = drawn_map("The ferry landing", [
        mark("character", "Erika", 2, 2), mark("character", JEFF, 2, 2), mark("place", "Old crane", 6, 0, "🏗️", 3, 3),
        mark("person", "The ferryman", 8, 2, "🧔"), mark("exit", "Path to town", 0, 13, "🚪"),
        mark("hazard", "Loose cable", 2, 2), mark("hazard", "Fast current", 14, 4, "🌀", 4, 10)],
        details=[{"ground": "d", "x": 9, "y": 6, "w": 3, "h": 1}])

    def test_comes_with_the_scene(self):
        self.config["sheets_key"] = "k"
        self.game.tick()
        self.says("erika", "!play erika")
        self.says("erika", "!map")
        self.assertIn("no map yet", self.discord.posts[-1])
        self.replies = [scene(maps=[self.LANDING])]
        self.says("erika", "!start")
        drawn, left_out = self.discord.posts[-2:]
        self.assertEqual(self.discord.posts[-3], "The river hums.")
        self.assertEqual(drawn, "\n".join([
            "🗺️ **The ferry landing** · one square is about 5 feet",
            "🟩🟩🟩🟩🟩🟩🏗️🏗️🏗️🟩🟦",
            "🟩🟩🧭🟩🟩🟩🏗️🏗️🏗️🟩🟦",
            "🟩🟩🍂🟩🟩🟩🏗️🏗️🧔🟩🟦",
            *["🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟦"] * 3,
            "🟩🟩🟩🟩🟩🟩🟩🟩🟩🟫🟫",
            *["🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩🟦"] * 6,
            "🚪🟩🟩🟩🟩🟩🟩🟩🟩🟩🟦",
            "🍂 Erika · 🧭 Jeff",
            "🧔 The ferryman · 🏗️ Old crane",
            "Ways out: 🚪 Path to town",
            "Dangers: ⚠️ Loose cable (Erika there) · 🌀 Fast current (off to the east)",
            "**Distances in feet**",
            "🍂 Jeff 5 · The ferryman 30 · Loose cable here · Old crane 20 · Path to town 55",
            "🧭 Erika 5 · The ferryman 30 · Loose cable 5 · Old crane 20 · Path to town 60",
            "-# 🟩 grass · 🟦 water · 🟫 dirt or wood · north is up"]))
        self.assertEqual(left_out, "Elsewhere: William, Quinlan, Maegen")
        shown = self.shown[-1]
        self.assertEqual(shown["ground"]["w"], {"name": "water", "icon": "🟦"})
        one = shown["rounds"][-1]["maps"][0]
        self.assertEqual((one["cols"], one["rows"], one["feet"], one["ground"][0]), (18, 14, 5, "ggggggggggwwwwwwww"))
        erika = one["things"][0]
        self.assertEqual(erika.pop("near")[-1], {"name": "Fast current", "kind": "hazard", "feet": 60})
        self.assertEqual(erika, {"kind": "character", "who": "erika", "icon": "🍂", "x": 2, "y": 2})
        self.assertIn({"kind": "place", "name": "Old crane", "icon": "🏗️", "x": 6, "y": 0, "w": 3, "h": 3}, one["things"])
        self.game = self.new_game()  # as after a restart
        self.says("erika", "!map")
        self.assertEqual(self.discord.posts[-2:], [drawn, left_out])
        self.assertIn('"near": [{"name": "Loose cable"', self.game.scene_prompt({}, [], False))
        self.says("erika", "I wave")
        self.says("erika", "!go")  # a scene without a map
        self.assertEqual(self.discord.posts[-1], "The river hums.")
        self.assertNotIn("maps", self.shown[-1]["rounds"][-1])
        remembered = self.game.scene_prompt({}, [], False).split("# Places you have mapped before")[1]
        self.assertIn("Old crane", remembered.split("\n\n")[1])
        self.assertNotIn("ferryman", remembered.split("\n\n")[1])

    def tidy(self, given, last=(), known=()):
        return minimap.tidy(given, list(last), list(known), PARTY, CAMPAIGN["map_icons"])

    def test_what_did_not_move_stays_put(self):
        first = self.tidy([self.LANDING])
        moved = drawn_map("The ferry landing", [mark("character", JEFF, 9, 9), mark("person", "A heron", 12, 1, "🐦")],
                          ground=[], feet=99, same=True, gone=["Loose cable", "The ferryman"])
        second = self.tidy([moved], first)
        self.assertEqual([second[0][k] for k in ("ground", "feet", "scale")], [first[0][k] for k in ("ground", "feet", "scale")])
        before, after = ({t["name"]: t for t in maps[0]["things"]} for maps in (first, second))
        self.assertEqual(set(after), {"Erika", "Jeff", "A heron", "Old crane", "Path to town", "Fast current"})
        self.assertEqual((after["Jeff"]["x"], after["Jeff"]["y"]), (9, 9))
        for name in ("Erika", "Old crane", "Path to town", "Fast current"):
            self.assertEqual(after[name], before[name])
        # Erika walks into the shed, so the landing no longer has her.
        shed = drawn_map("Net shed", [mark("character", "Erika", 1, 1)], ground=["ddddddddd"] * 7)
        third = self.tidy([dict(moved, things=[]), shed], second)
        self.assertEqual([[t["name"] for t in m["things"] if t["kind"] == "character"] for m in third], [["Jeff"], ["Erika"]])
        # Back after a while: the place is the same, and whoever was there isn't assumed to be.
        known = minimap.remember([], third)
        back = self.tidy([drawn_map("the ferry landing", [mark("character", "Maegen", 3, 3)], ground=[], same=True)], [], known)
        self.assertEqual({t["name"] for t in back[0]["things"]}, {"Maegen", "Old crane", "Path to town", "Fast current"})
        self.assertEqual(back[0]["ground"], first[0]["ground"])

    def test_someone_new_fits_on_a_crowded_map(self):
        crowd = [mark("person", f"Neighbor {n}", n, 0) for n in range(minimap.MOST_PEOPLE)]
        self.begin()
        self.replies = [scene(maps=[drawn_map("Market", crowd)]),
                        scene(maps=[drawn_map("Market", [mark("person", "Newcomer", 5, 5)], same=True)])]
        for expected in ("Neighbor 15", "Newcomer"):
            self.says("erika", "I look around")
            self.says("erika", "!go")
            names = [t["name"] for t in self.game.state["maps"][0]["things"]]
            self.assertEqual(len(names), minimap.MOST_PEOPLE)
            self.assertIn(expected, names)
        self.assertIn("The map of Market was full, so it leaves out Neighbor 15.", self.logs)
        many = self.tidy([drawn_map("Market", [mark("exit", f"Door {n}", n, 0) for n in range(9)])])
        self.assertEqual([t["name"] for t in many[0]["things"]], [f"Door {n}" for n in range(8)])

    def test_a_game_under_way_keeps_its_map(self):
        self.begin()
        old = {"name": "Yard", "cols": 9, "rows": 7, "scale": "One square is about 10 feet", "ground": ["gggggwwww"] * 7,
               "things": [{"kind": "character", "who": "erika", "name": "Erika", "icon": "🍂", "x": 1, "y": 3},
                          {"kind": "place", "name": "Barn", "icon": "🏠", "x": 4, "y": 3, "w": 2, "h": 1}]}
        self.game.state.update(maps=[old], known_maps=[dict(old, things=old["things"][1:])])
        self.game.save()
        for _ in range(2):  # once is enough
            self.game = self.new_game()
            self.game.save()
        one = self.game.state["maps"][0]
        self.assertEqual((one["cols"], one["rows"], one["feet"], one["ground"][13]), (18, 14, 5, "ggggggggggwwwwwwww"))
        self.assertEqual([(t["x"], t["y"], t.get("w"), t.get("h")) for t in one["things"]], [(2, 6, None, None), (8, 6, 4, 2)])
        self.assertIn("Barn 30", minimap.draw(one))
        self.assertNotIn("Distances", minimap.draw(minimap.finer(dict(old, scale=""))))

    def test_fits_a_phone(self):
        def rows(maps):
            text = minimap.draw(maps[0]).splitlines()
            return text, [sum(line.count(icon) for icon in ("🟩", "🟦", "🍂", "🧭", "🏠")) for line in text[1:15]]

        text, wide = rows(self.tidy([drawn_map("Bank", [mark("character", "Erika", 17, 0), mark("place", "Barn", 0, 0)])]))
        self.assertEqual(wide, [11] * 14)
        self.assertTrue(text[1].endswith("🍂"))
        self.assertIn("🏠 Barn (off to the west)", text)
        text, wide = rows(self.tidy([drawn_map("Bank", [mark("character", "Erika", 17, 0), mark("character", JEFF, 0, 0)])]))
        self.assertEqual(wide[:7], [9] * 7)
        self.assertTrue(text[1].startswith("🧭") and text[1].endswith("🍂"))
        self.assertIn("🍂 Jeff 85", text)
        self.assertIn("half size", text[-1])
        self.assertEqual(text[0], "🗺️ **Bank** · one square is about 10 feet")

    def test_a_crowd_asks_for_a_close_up(self):
        crowd = [mark("character", "Erika", 4, 4), mark("character", JEFF, 6, 4), mark("person", "Ann", 9, 5)]
        self.begin()
        self.replies = [scene(maps=[drawn_map("Market", crowd + [mark("character", "Maegen", 17, 13)], feet=10)])]
        self.says("erika", "I look around")
        self.says("erika", "!go")
        self.assertNotIn("close-up would help", self.game.scene_prompt({}, [], False))
        self.replies = [scene(maps=[drawn_map("Market", [mark("person", "Bo", 5, 8)], same=True)])]
        self.says("erika", "I look around")
        self.says("erika", "!go")
        self.assertIn("- Market: Erika, Jeff, Ann, Bo are close together. If the next scene stays with them there, "
                      "draw a close-up at about 3 feet a square.", self.game.scene_prompt({}, [], False))
        # The close-up has the crowd, and the larger map keeps whoever is far away.
        near = drawn_map("Market: the well", [dict(t, x=2 * n, y=2 * n) for n, t in enumerate(crowd)], feet=3)
        wide = drawn_map("Market", [mark("place", "The well", 6, 5)], same=True, gone=["Erika", JEFF, "Ann", "Bo"])
        self.replies = [scene(maps=[near, wide])]
        self.says("erika", "I look around")
        self.says("erika", "!go")
        maps = self.game.state["maps"]
        self.assertEqual([[t["name"] for t in one["things"]] for one in maps], [["Erika", "Jeff", "Ann"], ["Maegen", "The well"]])
        self.assertEqual([one["feet"] for one in maps], [3, 10])
        self.assertEqual(minimap.crowded(maps), "")

    def test_drawn_again_in_the_middle_of_a_round(self):
        self.config["sheets_key"] = "k"
        self.game.tick()
        self.says("erika", "!play erika")
        self.says("erika", "!map closer")
        self.assertIn("no map yet", self.discord.posts[-1])
        self.replies = [scene(maps=[self.LANDING])]
        self.says("erika", "!start")
        self.says("stranger", "!map closer")
        self.says("erika", "I climb the crane")
        before = json.loads(json.dumps(self.game.state))
        self.prompts.clear()
        near = drawn_map("The landing: the crane", [mark("character", "Erika", 3, 3), mark("character", JEFF, 9, 9)], feet=2)
        self.replies = [{"maps": [near]}]
        self.says("erika", "!map closer Jeff is further off")
        self.assertEqual(len(self.prompts), 1)
        self.assertTrue(self.prompts[0].endswith('"Jeff is further off"'))
        self.assertNotIn("climb the crane", self.prompts[0])
        self.assertIn("drawing the map again", self.discord.posts[-3])
        self.assertTrue(self.discord.posts[-2].startswith("🗺️ **The landing: the crane** · one square is about 2 feet"))
        after = self.game.state
        for kept in ("round", "round_start", "deadline", "scenes", "facts", "secret", "recap", "sheets", "redraw"):
            self.assertEqual(after[kept], before[kept], kept)
        shown = self.shown[-1]["rounds"][-1]
        self.assertEqual([one["name"] for one in shown["maps"]], ["The landing: the crane"])
        self.assertEqual(shown["scene"], "The river hums.")
        self.assertIn("I climb the crane", json.dumps(shown["turns"]))
        # The larger map is still known, and a map that loses someone is turned down.
        self.assertIn("The ferry landing", [one["name"] for one in after["known_maps"]])
        self.replies = [{"maps": [dict(near, things=near["things"][:1])]}]
        self.says("erika", "!map closer")
        self.assertIn("the old one stays", self.discord.posts[-1])
        self.assertEqual(minimap.who(self.game.state["maps"]), {"erika", "jeff"})
        # If Claude can't answer just now, it's tried again by itself.
        self.replies = [ClaudeError("busy"), {"maps": [near]}]
        self.says("erika", "!map closer")
        self.assertEqual(self.game.state["redraw"], "")
        self.later(60)
        self.assertIsNone(self.game.state["redraw"])
        self.assertEqual(sum("The landing: the crane" in post for post in self.discord.posts), 2)

    def test_a_messy_map_still_draws(self):
        messy = drawn_map("@everyone **here**", [
            mark("character", "Nobody", 1, 1), mark("character", "Erika", -4, 99), mark("person", "", 2, 2),
            mark("person", "Ann", 2, 2, "not an emoji"), mark("person", "Bo", 2, 2, "🍂"),
            mark("place", "Barn", 17, 13, "🟩", 50, -3)], ground=["gx", "wwwwwwwwwwwwwwwwww", ""], feet=-3,
            details=[{"ground": "?", "x": 0, "y": 0, "w": 9, "h": 9}, {"ground": "b", "x": 16, "y": -1, "w": 40, "h": 0}])
        maps = self.tidy([messy, dict(messy, same_place=True), dict(messy, things=[])])
        self.assertEqual([t["name"] for t in maps[0]["things"]], ["Erika", "Ann", "Bo", "Barn"])
        self.assertEqual([t["name"] for t in maps[1]["things"]], ["Ann", "Bo", "Barn"], "Erika is in one place")
        self.assertEqual(maps[0]["ground"], ["g" * 16 + "bb", "g" * 18] + ["w" * 18] * 2 + ["g" * 18] * 10)
        icons = [t["icon"] for t in maps[0]["things"]]
        self.assertEqual(len(set(icons)), 4)
        drawn = minimap.draw(maps[0])
        self.assertNotIn("@", drawn)
        self.assertNotIn("Distances", drawn)
        self.assertEqual(len(maps), 2)

    def test_every_icon_is_a_plain_emoji(self):
        for icon in [*CAMPAIGN["map_icons"].values(), *minimap.USUAL_ICON.values(), *minimap.SPARE_ICONS]:
            self.assertRegex(icon, minimap.ONE_EMOJI)
        self.assertEqual(set(CAMPAIGN["map_icons"]), {name.split()[0] for name in PARTY})


class WebsiteOnly(Table):
    """Someone who plays the whole game on the website and never sees Discord."""

    def setUp(self):
        super().setUp()
        self.config["sheets_key"] = "k"

    def join(self, name):
        return self.website(name, "\N{WAVING HAND SIGN} joined the game")

    def test_a_whole_round(self):
        self.game.tick()
        self.join("Quinlan")
        self.assertEqual(self.shown[-1]["players"], {"quinlan": {"mode": "wait", "away": False, "skipping": False}})
        self.says("jeff", "!play jeff")
        self.replies = [scene(scene="A bell rings.", recap="A bell rang.", secret_notes="TWIST",
                              roll_for=[{"character": "Quinlan", "reason": "to climb"}])]
        self.website("Quinlan", "!start")
        now = self.shown[-1]
        self.assertEqual((now["started"], now["round"], now["recap"]), (True, 1, "A bell rang."))
        self.assertEqual(now["rounds"][-1]["scene"], "A bell rings.")
        self.assertEqual((sorted(now["waiting"]), now["to_roll"]), (["jeff", "quinlan"], {"quinlan": "to climb"}))
        self.assertEqual([s["writing"] for s in self.shown[-2:]], [True, False])
        self.game.state["retry_at"] = self.clock + 30
        question = self.website("Quinlan", "? how old is it")
        self.assertEqual(self.shown[-1]["rounds"][-1]["answers"],
                         [{"asked": [{"who": "quinlan", "text": "how old is it", "id": question["id"]}], "answer": ""}])
        self.replies = [{"answer": "Very old."}]
        self.later(1)
        self.website("Quinlan", f"{TICK} rolled **17** on a d20")
        turn = self.website("Quinlan", "I become a heron")
        now = self.shown[-1]
        self.assertEqual(now["rounds"][-1], {
            "number": 1, "scene": "A bell rings.", "turns": [{"who": "quinlan", "text": "I become a heron", "id": turn["id"], "web": True}],
            "rolls": {"quinlan": 17},
            "answers": [{"asked": [{"who": "quinlan", "text": "how old is it", "id": question["id"]}], "answer": "Very old."}]})
        self.assertEqual((now["waiting"], now["to_roll"]), (["jeff"], {}))
        self.replies = [scene(scene="Up it flies.", background=[{"character": JEFF, "event": "Held the rope."}])]
        self.website("Quinlan", "!go")
        now = self.shown[-1]
        self.assertEqual([r["scene"] for r in now["rounds"]], ["A bell rings.", "Up it flies."])
        self.assertEqual(now["rounds"][0]["turns"], [{"who": "quinlan", "text": "I become a heron", "id": turn["id"], "web": True}])
        self.assertEqual(now["background"], {"jeff": ["Held the rope."]})
        self.website("Quinlan", "!skip")
        self.assertTrue(self.shown[-1]["players"]["quinlan"]["skipping"])
        self.assertNotIn("TWIST", json.dumps(self.shown))

    def test_joining_is_not_a_turn(self):
        self.begin("jeff")
        self.join("Quinlan")
        self.assertEqual(self.shown[-1]["rounds"][-1]["turns"], [])
        self.assertIn("quinlan", self.shown[-1]["waiting"])

    def test_sent_when_something_changes_and_now_and_then(self):
        self.begin("jeff")
        self.later(1)
        count = len(self.shown)
        self.later(1)
        self.assertEqual(len(self.shown), count)
        self.later(10)
        self.assertEqual(len(self.shown), count + 1)

    def test_trouble_never_holds_up_the_game(self):
        self.table_error = SheetsError("The website answered 401", 401)
        self.begin("jeff")
        self.says("jeff", "I knock")
        self.says("jeff", "!go")
        self.later(5)
        self.assertEqual(self.discord.posts, ["The river hums."])
        self.assertEqual(len([line for line in self.logs if "play page" in line]), 1)
        self.table_error = None
        self.later(2)
        self.assertEqual(self.shown[-1]["round"], 2)

    def test_a_game_saved_before_the_play_page(self):
        self.begin("jeff")
        saved = self.data / "state.json"
        state = json.loads(saved.read_text(encoding="utf-8"))
        del state["rounds"]
        saved.write_text(json.dumps(state), encoding="utf-8")
        self.game = self.new_game()
        self.game.tick()
        self.assertEqual(self.shown[-1]["rounds"][0]["scene"], "The river hums.")

    def test_sending_over_http(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_PUT(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                seen.append((self.path, self.headers["Authorization"], body))
                self.send_response(200 if len(seen) == 1 else 401)
                self.end_headers()

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        address = f"http://127.0.0.1:{server.server_port}"
        table.send(address, "k", {"round": 1})
        self.assertEqual(seen, [("/api/table", "Bearer k", {"round": 1})])
        with self.assertRaises(SheetsError):
            table.send(address, "k", {})


class Dice(Table):
    def ask_erika(self):
        self.begin()
        self.replies = [scene(roll_for=[{"character": "Erika", "reason": "to keep the raft steady."},
                                        {"character": "Nobody", "reason": "x"}])]
        self.says("jeff", "I cast off")
        self.says("jeff", "!go")

    def turn(self, name):
        text = self.prompts[-1].split("What the players did this round:\n")[1].split("\n\nAbsent")[0]
        return next((t for t in json.loads(text) if t["character"] == name), None)

    def test_first_roll_after_the_request_counts(self):
        with mock.patch.object(random, "randint", side_effect=[3, 17, 5, 9, 11]):
            self.begin()
            self.says("erika", "!roll")
            self.assertIn("rolled **3**. Just for fun", self.discord.posts[-1])
            self.replies = [scene(roll_for=[{"character": "Erika", "reason": "to keep the raft steady"}])]
            self.says("erika", "I push off")
            self.game.state["rolls_wanted"] = {}
            self.says("erika", "!go")  # uses 17 quietly
            self.assertEqual(self.turn("Erika")["roll_was_asked_for"], "")
            self.assertIn("**Erika**, roll to keep the raft steady.", self.discord.posts[-1])
            self.says("erika", "!roll")
            self.assertIn("rolled **5**.", self.discord.posts[-1])
            self.website("Erika", "\N{GAME DIE} rolled **20** on a d20")
            self.says("erika", "!roll")
            self.assertIn("Just for fun", self.discord.posts[-1])
            self.says("jeff", "!go")
        self.assertEqual(self.turn("Erika"),
                         {"character": "Erika", "roll": 5, "roll_was_asked_for": "to keep the raft steady", "player_typed": []})
        self.assertEqual(self.game.state["rolls"], {})

    def test_website_roll(self):
        self.ask_erika()
        self.says("jeff", "\N{GAME DIE} rolled **20** on a d20")
        self.website("Erika", "\N{GAME DIE} rolled **99** on a d20")
        self.assertEqual(self.game.state["rolls"], {})
        message = self.website("Erika", "\N{GAME DIE} rolled **16** on a d20")
        self.assertEqual(self.game.state["rolls"], {"Erika": 16})
        self.assertIn(message["id"], self.discord.ticks)
        self.website("William", "\N{GAME DIE} rolled **20** on a d20")
        self.assertEqual(self.game.state["rolls"], {"Erika": 16})
        self.assertNotIn("William", self.game.turns_in(self.discord.messages))

    def test_nobody_waits_for_a_roll(self):
        self.ask_erika()
        self.says("jeff", "I hold the rope")
        self.replies = [ClaudeError("busy"), scene()]
        self.says("jeff", "!go")
        first = self.game.state["rolled_for"]["Erika"]
        self.later(6)
        self.assertIn(f"rolled **{first}** for Erika", self.discord.posts[-2])
        self.assertIn("Rolls made for absent characters", self.prompts[-1])
        self.assertEqual(self.game.state["rolled_for"], {})

    def test_a_roll_alone_leaves_time_for_words(self):
        self.ask_erika()
        rounds = len(self.prompts)
        for user in ("jeff", "william", "quinlan"):
            self.says(user, "I hold on")
        self.says("erika", "!roll")
        self.later(5)
        self.assertEqual(len(self.prompts), rounds)
        self.later(6)
        self.assertEqual(len(self.prompts), rounds + 1)

    def test_roll_sent_before_the_request_is_only_for_fun(self):
        self.begin()
        self.says("jeff", "I leave")
        def slow(*args):
            self.add("jeff", "!roll")
            return scene(roll_for=[{"character": JEFF, "reason": "to land well"}])
        self.game.ask = slow
        self.says("jeff", "!go")
        self.later(1)
        self.assertEqual(self.game.state["rolls"], {})
        self.says("jeff", "!roll")
        self.assertIn(JEFF, self.game.state["rolls"])


class Pictures(Table):
    def play_round(self, *pictures):
        self.replies = [scene(pictures=[dict(zip(("kind", "name", "looks"), p)) for p in pictures])]
        self.says("jeff", "I knock")
        self.says("jeff", "!go")

    def test_prompts_go_to_their_own_channel_once(self):
        self.config["art_channel_id"] = "2"
        self.begin()
        mara = ("character", "Mara Finch", "A tall ferrywoman in a ```patched``` coat.")
        self.play_round(mara, ("character", "Quinlan", "Horns."), ("place", "St. Johns", "A bridge."),
                        ("place", "The Bell Tower", "Ivy and brass."), ("scene", "Third", "Too many."))
        self.assertEqual([c for c, _ in self.discord.elsewhere], ["2", "2"])
        first, second = (text for _, text in self.discord.elsewhere)
        self.assertIn("character-mara-finch.png", first)
        self.assertEqual(first.count("```"), 2)
        self.assertIn("place-the-bell-tower.png", second)
        self.assertIn("transparent background", second)
        self.assertEqual(self.discord.posts, ["The river hums."])
        self.play_round(mara)
        self.assertEqual(len(self.discord.elsewhere), 2)
        self.assertIn("Mara Finch, The Bell Tower", self.prompts[-1])

    def test_a_lost_channel_does_not_stop_the_story(self):
        self.config["art_channel_id"] = "2"
        self.begin()
        self.discord.closed = ["2"]
        self.play_round(("character", "Mara", "Tall."))
        self.play_round()
        self.assertEqual(self.discord.posts, ["The river hums."] * 2)

    def test_prompts_fit_in_one_message(self):
        for kind in art.KINDS:
            looks = "Jeff, Rook and Kylie. " + "long words " * 200
            self.assertLess(len(art.prompt(kind, "N" * 40, looks, CAMPAIGN["art"], ["Jeff"])), 2000)

    def test_names_the_sheets_to_attach(self):
        party, companions = "portland-party-reference.jpg", "portland-companions-reference.jpg"
        people = "portland-story-people-reference.jpg"
        for kind, looks, sheets in (
            ("scene", "Jeff Ironwood-Hunt lifts the bell.", [party]),
            ("scene", "Erika and Deirdre on the roof.", [party, companions]),
            ("scene", "A drowned street at dusk.", [companions]),
            ("character", "She looks like Erika.", [companions]),
            ("scene", "Rook watches the river.", [people]),
            ("scene", "Pim hands Jeff a lantern while Guivnú sleeps.", [party, companions, people]),
            ("place", "A tower.", [companions]),
        ):
            text = art.prompt(kind, "Name", looks, CAMPAIGN["art"], ["Jeff", "Erika"])
            self.assertEqual([s for s in (party, companions, people) if s in text], sheets, looks)


class Trouble(Table):
    def test_claude_failure_keeps_actions_and_retries(self):
        self.begin()
        self.replies = [ClaudeError("limit reached"), ClaudeError("limit reached")]
        self.says("jeff", "I knock")
        self.says("jeff", "!go")
        self.later(1)
        self.assertEqual(len(self.prompts), 1)
        self.later(5)
        self.later(16)
        self.assertEqual(len(self.prompts), 3)
        self.assertIn("I knock", self.prompts[2])
        self.assertEqual(len([p for p in self.discord.posts if "breather" in p]), 1)
        self.assertEqual(self.discord.posts[-1], "The river hums.")

    def test_says_when_a_person_is_needed(self):
        self.begin()
        self.replies = [ClaudeError("Claude Code reported: Not logged in \u00b7 Please run /login")]
        self.says("jeff", "I knock")
        self.says("jeff", "!go")
        self.assertIn("Setup.bat", self.discord.posts[-1])

    def test_start_is_retried(self):
        self.game.tick()
        self.says("jeff", "!play jeff")
        self.replies = [ClaudeError("busy")]
        self.says("jeff", "!start")
        self.assertFalse(self.game.state["started"])
        self.later(6)
        self.assertTrue(self.game.state["started"])

    def test_restart_posts_a_saved_scene_once(self):
        self.begin()
        self.says("jeff", "I knock")
        def write_then_drop(*args):
            self.discord.fail = True
            return scene(scene="Knock knock.")
        self.game.ask = write_then_drop
        with self.assertRaises(DiscordError):
            self.says("jeff", "!go")
        self.discord.fail = False
        self.game = self.new_game()
        self.later(1)
        self.later(1)
        self.assertEqual(self.discord.posts, ["Knock knock."])
        self.assertEqual(self.prompts, [])

    def test_daily_limit(self):
        self.config["max_calls_per_day"] = 2
        self.begin()
        for _ in range(3):
            self.says("jeff", "I knock")
            self.says("jeff", "!go")
        self.assertEqual(len(self.prompts), 1)
        self.says("jeff", "? is anyone there")
        told = [post for post in self.discord.posts if "today's limit" in post]
        self.assertEqual(len(told), 1, "said once, not every time")
        self.assertRegex(told[0], r"around \d+:\d\d [AP]M")
        self.assertTrue(any("max_calls_per_day" in line for line in self.logs))
        self.replies = [{"answer": "Only the river."}]
        self.later(25 * 60)
        self.assertEqual(len(self.prompts), 3, "the question and the round both carry on")

    def test_secrets_stay_out_of_sight(self):
        self.replies = [scene(secret_notes="The ferryman did it")]
        self.begin()
        for text in ("I knock", "!recap", "!status", "!go"):
            self.says("jeff", text)
        self.assertIn("The ferryman did it", self.prompts[0])
        saved = "".join(p.read_text(encoding="utf-8") for p in self.data.rglob("*.json"))
        for place in (saved, "".join(self.logs), "".join(self.discord.posts)):
            self.assertNotIn("ferryman", place)
        self.assertNotIn("knock", "".join(self.logs))


class Pieces(unittest.TestCase):
    def test_cutoff(self):
        self.assertEqual(datetime.fromtimestamp(next_cutoff(NOON, "20:00")), datetime(2026, 12, 26, 20))
        self.assertEqual(datetime.fromtimestamp(next_cutoff(NOON, "12:00")), datetime(2026, 12, 27, 12))

    def test_split_text(self):
        text = "\n\n".join("word " * 60 for _ in range(20))
        parts = split_text(text)
        self.assertTrue(all(len(p) <= 1900 for p in parts))
        self.assertEqual(" ".join(parts).split(), text.split())
        self.assertEqual("".join(split_text("x" * 4000)), "x" * 4000)

    def test_real_profiles_load(self):
        folder = Path(__file__).resolve().parent.parent / "characters"
        if not folder.exists():
            self.skipTest("the character bible isn't merged yet")
        self.assertEqual(set(load_characters(folder)), set(PARTY))

    def test_discord_over_http(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                limited = len(seen) == 1
                after = int(self.path.split("after=")[1].split("&")[0])
                page = [{"id": str(n)} for n in range(min(after + 100, 150), after, -1)]
                body = json.dumps({"retry_after": 0} if limited else page).encode()
                self.send_response(429 if limited else 200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        discord = Discord("t", api=f"http://127.0.0.1:{server.server_port}")
        found = discord.messages_after("1", "0")
        self.assertEqual([int(m["id"]) for m in found], list(range(1, 151)))

    def test_claude_is_called_safely(self):
        stand_in = Path(__file__).resolve().parent / "stand_in_claude.py"
        real_run = subprocess.run

        def run(command, **options):
            return real_run([sys.executable, str(stand_in), *command[1:]], **options)

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(claude_dm, "find_claude", return_value="claude"), \
                mock.patch.object(claude_dm.subprocess, "run", run), \
                mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "paid"}):
            heard = json.loads(claude_dm.ask("Guivnŭ “barks”", claude_dm.ANSWER_SCHEMA, folder)["answer"])
            self.assertEqual(heard["prompt"], "Guivnŭ “barks”")
            self.assertFalse(heard["paid_key"])
            self.assertEqual(heard["tools"], "")
            self.assertEqual(heard["schema"], claude_dm.ANSWER_SCHEMA)
            with self.assertRaisesRegex(ClaudeError, "hit your limit"):
                claude_dm.ask("LIMIT", claude_dm.ANSWER_SCHEMA, folder)


if __name__ == "__main__":
    unittest.main()
