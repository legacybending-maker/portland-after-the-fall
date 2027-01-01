# The automatic dungeon master

A small program for a Windows computer. It checks the family's Discord server every 20 seconds, gathers what everyone's characters do, and asks Claude for the next scene when the round is ready. It uses your own Claude plan.

## Set it up (about 15 minutes, once)

You need a paid Claude plan and a Discord server you own.

### 1. Make the bot on Discord

1. Open the [Discord Developer Portal](https://discord.com/developers/applications), choose **New Application** and name it.
2. Open **Bot** on the left. Turn on **Message Content Intent** and save.
3. On the same page choose **Reset Token**, then **Copy**. Treat the token like a password. It goes only into the setup window, never into a chat, a document or GitHub.

### 2. Run the setup

1. Get `portland-dungeon-master.zip` from the project's Library, where Claude shares files. GitHub's own **Download ZIP** also runs, but it doesn't have the campaign, only a made-up practice story. Right-click the file and choose **Extract All**.
2. Open the `dungeon-master` folder and double-click **Setup.bat**. Windows may warn you about a downloaded file. Choose **More info**, then **Run anyway**.
3. Follow the questions. Setup installs Python and Claude Code if they're missing, signs you in to Claude, invites the bot, and makes the `#story`, `#table-talk` and `#art-prompts` channels.
4. The next question is optional: should the program update the website, keep a record of the campaign and back up the whole story? If you say yes, a GitHub page opens to make a key. Choose **Only select repositories**, pick the ones that setup names, then **Generate token**, and paste the key into the setup window. It lasts a year.
5. The last question makes a key that lets someone play the whole game on the website, and leave the dungeon master private notes there. Say yes unless everyone is on Discord. Setup shows the key and says where it goes in Cloudflare. If the website isn't live yet, run Setup.bat again later to see the key.
6. Setup starts the dungeon master when it finishes. It runs in the background, so you can close the window.

### 3. Protect your plan and your secrets

- Turn [usage credits](https://claude.ai/settings/usage) off. Then the game can never cost more than your plan.
- Set Windows to stay awake: **Settings > System > Power**, sleep **Never** when plugged in.

## Play

Type `!play` and a name in `#story` to take a character, such as `!play Erika`. When everyone is in, someone types `!start`. After that, just say what your character does.

| Type | What it does |
| --- | --- |
| Plain words | Your action. Add to it or edit it until the round closes. An edit restarts the two-minute pause. If it came too late for the scene, it gets a ⌛. |
| `?` and a question | A quick answer that doesn't use your turn |
| `(` and anything | Table talk the dungeon master ignores |
| `!roll` | Rolls the die when the dungeon master asks you to. The website has a button for it too. |
| `!skip` | Sits this round out |
| `!skip William` | Moves on without someone, for this round |
| `!away` | Stops waiting for you until you next post |
| `!around` or `!wait` | Always plays around you, or waits for you again |
| `!go` | Moves on now with whoever has acted |
| `!sheet`, `!sheet Erika`, `!party` | Your stats and pack, someone else's, or everyone's |
| `!notes`, `!notes Quinlan` | What a character has written down in the story |
| `!map` | The newest map of where everyone is |
| `!map closer` | Draws the newest map again, closer to the action, without touching the round. You can add what looks wrong, such as `!map closer Ann should be by the door`. |
| `!recap`, `!status`, `!help` | The story so far, who has acted, and these commands |

Turns sent from the campaign website count too. They arrive in `#story` through a Discord webhook named after the character. Someone who has only played there can still type `!play` later and keep their character.

**Nobody needs Discord.** The website's play page sits behind the family password and shows the scenes, answers, dice and whose turn it is, usually within half a minute. A player there can join, act, ask, roll, start the story, move on, skip a round or step away. The game itself still runs in `#story`, so what they write shows up there, and their page shows the actions and questions the other players post.

A round closes two minutes after the last awaited player acts, or at the daily cutoff. If nobody acts, the story holds.

**Dice** come up now and then, when a surprise would be fun. The dungeon master asks someone by name, and their first roll after that counts. Bold or funny ideas improve the odds, and there are no modifiers to add up. If someone doesn't roll before the round closes, it's rolled for them.

**Nobody holds up the game.** Rounds never wait for Maegen, but her action counts whenever she posts in time. Anyone who misses two rounds in a row stops being waited for until they post. Characters whose players are away do something small and fitting in the background. When the player returns, the bot tells them what it was, and they can change it.

## The party table

`#table-talk` and the party table on the website's play page are linked. What you write in one shows in the other within about half a minute, and so do edits and deletions. A note shared with the whole party on the website shows there too, marked 📌. Notes kept private or sent to chosen players never do. None of it is a turn, and the dungeon master doesn't read it. In Discord, only messages from people who have picked a character with `!play` go to the website. This needs the website key from setup.

## Reactions and replies

Players can react to each other's turns and questions, or reply to them, in Discord and on the website's play page. Each side shows what happened on the other. It's only between the players: the dungeon master never sees it, and it never counts as a turn.

In Discord, use **Reply** on another player's message. The program adds 💬 to show it's chat. A reply to the dungeon master's scene, or to your own message, still counts as your turn. Discord shows website reactions as the program's own, because it can't add them in a player's name. This needs the website key from setup.

## Maps

Each new scene comes with a small map, or one for each place if the party is split. It shows every character, the people who matter, the main structures, the ways out and the known dangers, and nothing the players haven't seen. The dungeon master is told to match it to the scene. Whatever it doesn't move stays exactly where it was, and the program works out the distances from the squares.

When people crowd into a small part of a place, the dungeon master draws a close-up, where each square covers less ground. Anyone far away is on the larger map beside it. The top of each map says how much a square covers.

A map is 18 squares wide and 14 high. Discord shows the 11 columns where everyone is, so it fits a phone, or the whole map at half size if people are further apart. The website has all of it. The program draws it from emoji, and the website draws its own from the same positions. Each character's icon is set under `map_icons` in `campaign.json`.

## Stats and packs

The dungeon master keeps these, and nobody else has to. They show on the website's play page and with `!sheet` or `!party`, and a short line after a scene says what changed. `!sheet` also says why each number last changed, and so does the website when you click one.

When a character writes something down in a turn, such as "I note down the ferry times", the dungeon master saves it in their journal. Everyone can read it on the website or with `!notes`. Notes that a player types on the website for themselves are separate, and the dungeon master doesn't see them.

- **Spirit** (0 to 5) is how much you have left in you. At zero you're out of the action for a while, never dead.
- **Sparks** (0 to 3) are earned by brave, kind or ridiculous moments. Say in your turn that you spend one, and that moment goes your way whatever the die says.
- **Pack** is what you carry. Everyday gear is assumed.
- **Hearth** (0 to 10) belongs to everyone, and is how strong your community is.

Someone whose player is away never loses anything. The names, sizes, meanings and starting packs are in the campaign's `campaign.json`. `about` is what players read, and `guide` is what the dungeon master follows. Change a `name` whenever you like, but keep the `id`, because the saved game uses it. Things added at the end of a starting pack reach a game already under way, and nothing gained or lost in play changes.

## Your character, in your words

On the website, each player can describe their own character: where they come from, their personality, and what they love, fear and hope for. The dungeon master reads it before every scene and treats it as true. The program never changes it.

A few minutes after someone finishes writing, the dungeon master writes a short "who you are in this world" portrait for the website. Portraits grow at the end of each chapter. They need the GitHub key from setup, and use at most half of the day's requests to Claude, so the story comes first.

Players can also leave the dungeon master a private note. It is never sent to Discord or GitHub by the program, and the dungeon master is told not to reveal it. It is stored scrambled, which stops accidents. The owner of this computer could still dig it out, so it's for surprises, not real secrets.

## Pictures

When the party meets someone who matters or finds a new place, a ready-made prompt appears in `#art-prompts`. Attach the reference sheets it names (they are all in the "Dnd media" Drive folder, and worth saving to your phone), paste the prompt into ChatGPT, and save the result to the Drive folder under the file name it gives. Then tell Claude in the project, who can put it on the website. A prompt describes only what the party has already seen, and there are at most two per round. It's fine to skip any of them.

## The whole story

After every scene and answer, the program writes down the whole game, for reading later or making a book. It is kept in Documents, in "Portland After the Fall - the whole story", and backed up to a private GitHub repository if the GitHub key includes it.

- **Chapters** hold every scene in full, with everyone's actions, questions, answers and dice, what absent characters were doing, and what characters wrote down.
- **Everything** holds every message in `#story`, word for word, with its time.
- **Art** holds the full-size pictures that have been added to the repository.

Rounds played before this was added are filled in from the saved games and from Discord. If anything couldn't be recovered, the first page says so. Nothing older is ever removed. It holds the family's own words, so keep the repository private. It has no plot secrets, private notes, `#table-talk` or notes from the website.

## Good to know

- **The computer must be on and awake.** If it's off, messages wait in Discord and the game catches up later.
- **It shares your plan's limits** with everything else you do in Claude. If a limit is reached, the bot says the dungeon master needs a breather and carries on after the reset. It asks Claude at most 24 times a day.
- **Secrets:** the dungeon master's private notes are stored scrambled on the computer. That stops accidents, not a determined reader.
- **The campaign** comes as one scrambled file, `campaign.dat`, inside the project's ZIP. It never goes in this repository.
- **The website** gets the story so far and newly found places after each round, first names only. It's public, so secrets never go there. If GitHub can't be reached, the game carries on and the program tries again later. Beginning a new story clears the old one from the website.
- **The record** is kept in the private repository for the dungeon master of a later campaign: the chapters, choices that mattered, people met, how characters changed and threads left open. It holds secrets, so players shouldn't open it. It never holds Discord messages. Each story gets its own file, so nothing is overwritten.
- **It runs with no window.** Open **Start.bat** any time to see whether it's running and what it last did, and **Stop.bat** to stop it. Stopping affects only this program. If you agreed in setup, it starts by itself when you sign in to Windows.
- **If it needs you,** it says so. If Claude is signed out, a message appears in `#story`. The same goes for reaching the daily limit on asking Claude. If the program has to stop, a small Windows message says why.
- **Updating:** open Stop.bat, get the newest ZIP from the project and run Setup.bat. The saved game is kept elsewhere, so it isn't affected.
- **A new story:** run Setup.bat again. It offers to put the current story away.

## Settings

Everything personal lives in `%LOCALAPPDATA%\PortlandDM`, outside this repository: the bot token, the GitHub key, the saved game, the last 30 rounds and a log without story text. Change these in `config.json` there, then open Stop.bat and Start.bat:

| Setting | Meaning | Starts as |
| --- | --- | --- |
| `cutoff` | When an unfinished round closes, in 24-hour time | `20:00` |
| `min_open_hours` | Shortest time a round stays open before a cutoff counts | `4` |
| `settle_seconds` | Pause for afterthoughts once everyone has acted | `120` |
| `check_every_seconds` | How often to look at Discord | `20` |
| `max_calls_per_day` | Most times to ask Claude in 24 hours | `24` |
| `book_folder` | Where to keep the copy of the whole story on this computer | a folder in Documents |
| `model` | A Claude model such as `opus` or `sonnet`. Empty uses your plan's usual one. | empty |
| `secrets_folder` | A folder to read the campaign from instead of `campaign.dat`: `always.md`, `chapter-0.md`, `chapter-1.md` and so on | empty |

## What belongs to the campaign, and what belongs to the program

Everything about this campaign is in [campaigns/portland-after-the-fall](campaigns/portland-after-the-fall), so another campaign can have its own folder. Setting `campaign` in `config.json` to a folder's name chooses it.

| File | What it holds |
| --- | --- |
| `campaign.json` | Where the characters are, who rounds never wait for, channel names, the stats and starting packs, the map icons, the art style, and the GitHub repositories for the website, the record and the whole story. Leave a repository out to go without it. |
| `guidance.md` | The tone and house rules for the dungeon master |
| `world.md` | What everyone knows about the setting |

The program's own files work for any campaign. [dungeon_master.md](dungeon_master.md) is how the dungeon master runs a game in general. `claude_dm.py` is the only file that talks to Claude: another AI could take its place by offering the same `ask` function, plus its own sign-in check in `dm.py`.

## Not here yet

Private solo arcs, secret actions, undo and automatic pictures.
