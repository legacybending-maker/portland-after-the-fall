"""Runs the Discord dungeon master from this computer.

    python dm.py setup    connect Discord and Claude (Setup.bat does this)
    python dm.py start    run the game in the background, or say how it's doing (Start.bat)
    python dm.py stop     stop the game (Stop.bat)
    python dm.py          run the game in this window
"""

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import traceback
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode

import background
import claude_dm
import paste
from discord_api import PERMISSIONS, Discord, DiscordError
from game import Game, NotesError, load_characters, load_notes, write_json
from github import GitHubError, Repository
from website import by_id, publish as publish_website

HERE = Path(__file__).resolve().parent
# Outside the program's folder, so a new download never touches the saved game.
DATA = Path(
    os.environ.get("PORTLAND_DM_DATA")
    or Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "share") / "PortlandDM"
)
CONFIG_FILE = DATA / "config.json"
BOT_TOKEN = re.compile(r"[\w-]{20,}\.[\w-]{5,}\.[\w-]{25,}")
GITHUB_KEY = re.compile(r"(?:github_pat|ghp)_\w+")
DEFAULTS = {
    "cutoff": "20:00",
    "campaign": "portland-after-the-fall",
    "check_every_seconds": 20,
    "settle_seconds": 120,
    "min_open_hours": 4,
    "max_calls_per_day": 24,
    "model": "",
    "secrets_folder": "",
    "book_folder": "",
    "github_key": "",
    "sheets_key": "",
}


def log(message):
    """Status only. Story text and players' messages never go in here."""
    line = f"{datetime.now():%Y-%m-%d %H:%M}  {message}"
    print(line, flush=True)
    path = DATA / "log.txt"
    if path.exists() and path.stat().st_size > 500_000:
        os.replace(path, DATA / "log.old.txt")
    with path.open("a", encoding="utf-8") as file:
        file.write(line + "\n")


def load_config():
    config = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        config.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")))
    return config


def load_campaign(config):
    """Everything that belongs to one campaign rather than to the program."""
    folder = HERE / "campaigns" / config["campaign"]
    if not (folder / "campaign.json").exists():
        sys.exit(f"There is no campaign called {config['campaign']} in the campaigns folder.")
    campaign = json.loads((folder / "campaign.json").read_text(encoding="utf-8-sig"))
    campaign.update(
        id=config["campaign"],
        guidance=(folder / "guidance.md").read_text(encoding="utf-8-sig"),
        world=(folder / "world.md").read_text(encoding="utf-8-sig"),
    )
    return campaign, load_characters(folder / campaign["characters"])


def campaign_notes(config):
    """The private notes, if any. Keeps a copy with the saved game for later downloads."""
    kept = DATA / "campaign.dat"
    supplied = HERE / "campaigns" / config["campaign"] / "campaign.dat"
    if not supplied.exists():
        supplied = HERE / "campaign.dat"
    notes = load_notes(config["secrets_folder"], supplied if supplied.exists() else kept)
    if supplied.exists() and not config["secrets_folder"]:
        shutil.copyfile(supplied, kept)
    return notes


# Setup


def choose(question, options, label):
    if len(options) == 1:
        print(f"{question} {label(options[0])}")
        return options[0]
    print(question)
    for number, option in enumerate(options, 1):
        print(f"  {number}. {label(option)}")
    while True:
        answer = input("Number: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            return options[int(answer) - 1]


def yes(question, default=True):
    answer = input(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not answer else answer.startswith("y")


def setup_claude():
    print("\n1 of 5: Claude")
    if not claude_dm.find_claude():
        sys.exit("Claude Code isn't installed. Run Setup.bat, which installs it.")
    status = claude_dm.sign_in_status()
    if not status.get("loggedIn"):
        print("A browser window will open. Sign in with the Claude account that has your plan.")
        claude_dm.run_claude(["auth", "login", "--claudeai"], creationflags=0)
        status = claude_dm.sign_in_status()
    if not status.get("loggedIn"):
        sys.exit("Claude isn't signed in yet. Run Setup.bat again when you're ready.")
    if status.get("authMethod") in ("api_key", "api_key_helper", "console"):
        sys.exit("Claude Code is using a paid API account instead of your plan. "
                 "Open a terminal, run 'claude auth logout', then run Setup.bat again.")
    print("Asking Claude for one line, to be sure it works...")
    folder = DATA / "empty"
    folder.mkdir(exist_ok=True)
    try:
        claude_dm.ask("# Quick questions to answer\n\nIs the dungeon master awake?",
                      claude_dm.ANSWER_SCHEMA, folder, load_config()["model"])
    except claude_dm.ClaudeError as error:
        sys.exit(f"Claude didn't answer. {error}")
    print("Claude is ready.")


def setup_discord(config, names):
    print("\n2 of 5: Discord")
    token = config.get("token", "")
    if token and not yes("Keep the bot token saved earlier?"):
        token = ""
    while True:
        token = token or ask_for_token()
        discord = Discord(token)
        try:
            bot = discord.call("GET", "/users/@me")
            break
        except DiscordError as error:
            if error.status == 401:
                print("Discord didn't accept that token. On the bot's page, choose Bot, then Reset Token, "
                      "and copy the new one.")
                token = ""
            else:
                print(f"{error}.")
                input("Press Enter to try again. ")
    print(f"Discord knows this bot as {bot.get('username', 'your bot')}.")
    config["token"] = token
    write_json(CONFIG_FILE, config)  # so closing the window from here on doesn't lose it
    while not discord.can_read_messages():
        print("The bot can't read messages yet. On its Bot page, turn on 'Message Content Intent' and save.")
        input("Press Enter when that's done. ")
    guilds = discord.call("GET", "/users/@me/guilds")
    while not guilds:
        link = f"https://discord.com/oauth2/authorize?client_id={bot['id']}&scope=bot&permissions={PERMISSIONS}"
        print(f"Add the bot to your server in the page that opens. If none opens, go to:\n{link}")
        webbrowser.open(link)
        input("Press Enter when it has joined. ")
        guilds = discord.call("GET", "/users/@me/guilds")
    guild = choose("Server:", guilds, lambda g: g["name"])
    try:
        channel = game_channel(discord, guild, names["story"], "The adventure. Say what your character does.")
        game_channel(discord, guild, names["table_talk"], "Planning and jokes. The dungeon master doesn't read this one.")
        prompts = game_channel(discord, guild, names["art"], "Ready-to-paste picture prompts for ChatGPT.")
        config["art_channel_id"] = prompts["id"]
        if channel["id"] != config.get("channel_id"):
            discord.post(channel["id"], "The dungeon master has arrived. Type `!help` to see how to play.")
    except DiscordError as error:
        if error.status != 403:
            raise
        sys.exit("The bot isn't allowed to make or use the game's channels. In Discord's server settings, "
                 "give its role 'View Channels', 'Send Messages' and 'Manage Channels', then run this again.")
    if config.get("channel_id") not in (None, channel["id"]):
        archive_story()  # a saved game belongs to the channel it was played in
    config["channel_id"] = channel["id"]


def ask_for_token():
    """A pasted bot token. Only Discord can say whether it still works."""
    print("Paste the bot token, then press Enter. You'll see a star for each character.")
    while True:
        pasted = paste.ask("Token: ")
        found = BOT_TOKEN.search(pasted)
        if found:
            print("Got it. Checking with Discord...")
            return found[0]
        if pasted:
            print(f"That isn't a bot token. It had {len(pasted)} characters, and a token has about 70, with two dots in it.")
        else:
            print("Nothing was pasted. Right-clicking in this window usually pastes.")
        print("Copy the token from the Bot page. It isn't the Application ID, Public Key or Client Secret.")


def game_channel(discord, guild, name, topic):
    """The server's channel with this name, made now if there isn't one."""
    for channel in discord.call("GET", f"/guilds/{guild['id']}/channels"):
        if channel["type"] == 0 and channel["name"] == name:
            print(f"Using #{name}.")
            return channel
    print(f"Making #{name}.")
    return discord.call("POST", f"/guilds/{guild['id']}/channels", {"name": name, "type": 0, "topic": topic})


def setup_game(config):
    print("\n3 of 5: The game")
    while True:
        answer = input(f"When should an unfinished round close each day? [{config['cutoff']}] ").strip()
        if not answer:
            break
        if re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", answer):
            config["cutoff"] = answer
            break
        print("Use 24-hour time, such as 20:00 for 8 PM.")
    state = DATA / "state.json"
    if state.exists() and json.loads(state.read_text(encoding="utf-8")).get("started"):
        if yes("There is a story in progress. Put it away and begin a new one?", default=False):
            archive_story()
    if os.name == "nt":
        shortcut(yes("Start the dungeon master by itself whenever you sign in to Windows?"))


def repository(config, campaign, use):
    """The GitHub repository a campaign uses for something, or None."""
    name = campaign.get(use)
    return Repository(config["github_key"], name) if name and config["github_key"] else None


def documents():
    """This person's Documents folder, wherever Windows keeps it."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
            return Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))
    except (ImportError, OSError):
        return Path.home() / "Documents"


def setup_github(config, campaign):
    names = [campaign[use] for use in ("website_repository", "record_repository", "book_repository") if campaign.get(use)]
    if not names:
        return
    print("\n4 of 5: The website and the campaign's record (optional)")
    print("After each round, the program can put the story on the website, and keep a private")
    print("record of the campaign that a future one can build on.")
    if not yes("Turn that on?"):
        config["github_key"] = ""
        return
    link = "https://github.com/settings/personal-access-tokens/new?" + urlencode({
        "name": "Dungeon master", "target_name": names[0].split("/")[0], "expires_in": 366, "contents": "write",
        "description": "Lets the dungeon master update the website and the campaign's record",
    })
    state_file = DATA / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    while True:
        if not config["github_key"] or not yes("Keep the GitHub key saved earlier?"):
            print("A GitHub page will open to make a key for this one job. If none opens, go to:")
            print(link)
            print("Under 'Repository access', choose 'Only select repositories' and pick:")
            for name in names:
                print("  " + name.split("/")[1])
            print("Then choose 'Generate token' and copy it. It stays on this computer.")
            webbrowser.open(link)
            pasted = paste.ask("Paste the key, or press Enter to skip: ")
            found = GITHUB_KEY.search(pasted)
            config["github_key"] = found[0] if found else ""
            if pasted and not found:
                print("That isn't a GitHub key. It should start with github_pat_.")
                continue
            if not pasted:
                print("Skipped. The game works without it, and Setup.bat can add it later.")
                return
        site = repository(config, campaign, "website_repository")
        archive = repository(config, campaign, "record_repository")
        trying = "the website"
        try:
            if site:
                publish_website(site, state.get("story", []), state.get("places", []),
                                by_id(state.get("portraits", {})), always=True)
            trying = "the record"
            if archive:
                archive.save(
                    "records/README.md",
                    "# Campaign records\n\nWritten by the dungeon master program. "
                    "They give away secrets, so players shouldn't read them.\n",
                    "Check that records can be saved", always=True)
            print("That works. Both will be kept up to date.")
            library = repository(config, campaign, "book_repository")
            if library:
                try:
                    library.listing("")
                    print("The whole story will be backed up too.")
                except GitHubError as error:
                    print(f"The backup of the whole story can't be reached yet. {error}.")
            return
        except GitHubError as error:
            config["github_key"] = ""
            print(f"That didn't work for {trying}. {error}.")
            print("Check that every repository listed is picked and that 'Contents' says 'Read and write'.")


def setup_sheets(config, campaign):
    if not campaign.get("website"):
        return
    print("\n5 of 5: Playing on the website (recommended)")
    print("With a key, the website can show the game behind your family password, so someone can play")
    print("without Discord. Players can also leave the dungeon master private notes there.")
    if config["sheets_key"]:
        if not yes("There is a key already. Show it again?", default=False):
            return
    elif not yes("Make a key?"):
        return
    else:
        config["sheets_key"] = secrets.token_urlsafe(32)
    print("In Cloudflare, open the website's project, then Settings, then Variables and Secrets.")
    print("Add a secret named SHEETS_KEY with this value:")
    print(f"\n  {config['sheets_key']}\n")
    print("Paste it only there. If the website isn't live yet, run Setup.bat again later to see the key.")


def archive_story():
    state = DATA / "state.json"
    if state.exists():
        folder = DATA / f"story-{datetime.now():%Y%m%d-%H%M%S}"
        folder.mkdir()
        os.replace(state, folder / "state.json")
        if (DATA / "saves").exists():
            shutil.move(str(DATA / "saves"), str(folder / "saves"))
        print(f"The earlier story is kept in {folder}")


def shortcut(wanted):
    """Add or remove a shortcut in the Windows Startup folder. It opens no window."""
    script = (
        "$p = Join-Path ([Environment]::GetFolderPath('Startup')) 'Portland Dungeon Master.lnk';"
        "if ($env:DM_WANTED -eq '1') {"
        " $s = (New-Object -ComObject WScript.Shell).CreateShortcut($p);"
        " $s.TargetPath = $env:DM_TARGET; $s.Arguments = $env:DM_ARGUMENTS; $s.WorkingDirectory = $env:DM_FOLDER;"
        " $s.WindowStyle = 7; $s.Save()"
        "} elseif (Test-Path $p) { Remove-Item $p }"
    )
    environment = dict(os.environ, DM_WANTED="1" if wanted else "0",
                       DM_TARGET=background.python_without_a_window(),
                       DM_ARGUMENTS=f'"{HERE / "dm.py"}" background', DM_FOLDER=str(HERE))
    done = subprocess.run(["powershell", "-NoProfile", "-Command", script], env=environment)
    if done.returncode:
        print("Windows didn't allow that. You can still open Start.bat yourself.")


def setup():
    config = load_config()
    campaign, party = load_campaign(config)
    if not party:
        sys.exit("The characters folder is missing. Download the whole repository, not just this folder.")
    if campaign_notes(config):
        print("Campaign notes found.")
    else:
        print("No campaign notes were found, so the dungeon master will make up a short practice story.")
    setup_claude()
    setup_discord(config, campaign["channels"])
    setup_game(config)
    write_json(CONFIG_FILE, config)  # so a problem in the last, optional step loses nothing
    setup_github(config, campaign)
    setup_sheets(config, campaign)
    write_json(CONFIG_FILE, config)
    print("\nAll set.")


# Running


def ready_config():
    config = load_config()
    if not config.get("token") or not config.get("channel_id"):
        sys.exit("Run Setup.bat first.")
    return config


def start():
    """Begin in the background, unless it's running already, and say how it's doing."""
    status = background.ask("status")
    if status is None:
        ready_config()
        try:
            background.Lock().release()
        except background.AlreadyRunning:
            sys.exit("Setup or an older copy is open in another window. Close that window first.")
        background.launch(HERE / "dm.py")
        end = time.monotonic() + 20
        while status is None and time.monotonic() < end:
            time.sleep(0.5)
            status = background.ask("status")
    path = DATA / "log.txt"
    if path.exists():
        print("Latest from the log:")
        for line in path.read_text(encoding="utf-8").splitlines()[-8:]:
            print("  " + line)
    if status is None:
        sys.exit("\nThe dungeon master didn't start. The log above may say why.")
    print(f"\nThe dungeon master is running in the background. {status}")
    print("You can close this window. Open Start.bat again to check on it, or Stop.bat to stop it.")


def stop():
    print("Stopping the dungeon master...")
    if background.stop():
        log("Stopped by Stop.bat.")
        print("It has stopped. The game is saved, and Start.bat brings it back.")
    else:
        print("The dungeon master wasn't running.")


def run(lock):
    config = ready_config()
    campaign, party = load_campaign(config)
    if not party:
        sys.exit("The characters folder is missing. Download the whole repository, not just this folder.")
    game = Game(
        Discord(config["token"]), config, DATA, party, campaign, campaign_notes(config),
        site=repository(config, campaign, "website_repository"),
        archive=repository(config, campaign, "record_repository"),
        library=repository(config, campaign, "book_repository"),
        book_folder=config["book_folder"] or documents() / f"{campaign['name']} - the whole story",
        log=log,
    )
    if game.notes and game.state["started"] and not game.state["from_notes"]:
        log("This story began before the campaign notes. To play the campaign, run Setup.bat and begin a new story.")
    log("The dungeon master is watching Discord.")
    lock.answer()
    trouble = None
    while not lock.stopping.is_set():
        pause = config["check_every_seconds"]
        try:
            game.tick()
            lock.status = f"It last looked at Discord at {clock_now()}."
            if trouble:
                log("Discord is back.")
                trouble = None
        except DiscordError as error:
            if error.status == 401:
                sys.exit("Discord no longer accepts the bot token. Run Setup.bat again.")
            if str(error) != trouble:
                trouble = str(error)
                log(f"{trouble}. Still trying.")
            pause = max(pause, 60)
        except Exception as error:  # keep going unattended; name the place, not the story
            place = traceback.extract_tb(error.__traceback__)[-1]
            log(f"Unexpected {type(error).__name__} at {Path(place.filename).name}:{place.lineno}. Still running.")
            pause = max(pause, 300)
        lock.stopping.wait(pause)


def clock_now():
    return f"{datetime.now():%I:%M %p}".lstrip("0")


def main():
    for stream in (sys.stdout, sys.stderr):
        if stream:  # there are none without a window
            stream.reconfigure(errors="replace")
    DATA.mkdir(parents=True, exist_ok=True)
    wanted = sys.argv[1] if len(sys.argv) > 1 else "run"
    if wanted == "start":
        start()
        return
    if wanted == "stop":
        stop()
        return
    if wanted == "setup" and background.stop():
        print("Pausing the dungeon master while you change things. Start.bat also brings it back.")
    try:
        lock = background.Lock()  # two copies would answer everything twice
    except background.AlreadyRunning:
        if wanted == "background":
            return
        sys.exit("The dungeon master is already running. Use Stop.bat, or close its window, first.")
    if wanted == "background":
        run_unseen(lock)
        return
    try:
        if wanted == "setup":
            setup()
            lock.release()
            start()
        else:
            run(lock)
    except (DiscordError, NotesError) as error:
        sys.exit(str(error))
    except (KeyboardInterrupt, EOFError):
        sys.exit("Stopped.")


def run_unseen(lock):
    """Run with no window. If it has to stop, say why in the log and in a Windows message."""
    try:
        run(lock)
        return
    except (SystemExit, DiscordError, NotesError) as error:
        reason = str(error)
    except Exception as error:
        reason = f"Something unexpected went wrong ({type(error).__name__})."
    lock.release()  # so Start.bat works while the message is still open
    log(f"Stopped: {reason}")
    background.show_message(f"The dungeon master has stopped.\n\n{reason}\n\nWhen that's fixed, open Start.bat.")


if __name__ == "__main__":
    main()
