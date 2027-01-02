# Campaign website

A public page for *Portland After the Fall*: the world, a zoomable map, the party, the gallery and later the story. It also has a private play page, so someone can play the whole game without Discord. There is nothing to build.

## What changes during the game

The dungeon master program writes `public/data/progress.json` after each round: story chapters, places the party has visited, and new places it found. The page adds those to `world.json`. **Don't edit `progress.json` by hand**, because the program replaces it. The page works without it.

To give a new place from `progress.json` a picture, run `tools/prepare_map_art.py picture.png ID` with the place's `id`. The page finds `art/map/ID.webp` by itself.

To give a chapter a picture, run `tools/prepare_story_art.py picture.png scene "Chapter title"`. The page finds `art/scene/chapter-title.webp` by itself.

That tool puts one picture above each chapter. For another from the same chapter, run it with a title of its own and add `{ "chapter": "", "title": "", "caption": "", "alt": "" }` to `moments` in `world.json`. It shows below the chapter's text. For a GIF, follow the note at the top of the tool.

To add a character the party has met, add `{ "name": "", "role": "", "about": "" }` to `met` in `world.json`, then run `tools/prepare_story_art.py picture.png character "Name"`. The mini-map uses the same picture for a person or creature of that name, even if the program words it a little differently. If the round crop there misses the face, save a square close-up as `<name>-face.webp` beside it and add `"face": true`. An area named after them, such as "Giant sturgeon's pool", shows the picture too. Say only what the players have already seen.

Pictures of the things in the packs are drawn by `tools/draw_item_art.py`, which also writes `public/data/items.json`. A picture belongs to a thing by its exact name. Anything found in play without one of its own gets a general picture (a key, a letter, a wrapped parcel) from the words in its name. For a painting instead, run `tools/draw_item_art.py --painted picture.png "The Understudy"`.

Everything else lives in [`public/data/world.json`](public/data/world.json). Keep each place's `id` as it is, because the program refers to places by id.

| To do this | Change this |
| --- | --- |
| Keep a place in full color | Set its `visited` to `true` |
| Add a place the party found | Add an entry to `places` with a `name`, `about`, `lat` and `lon`. The pin lands in the right spot by itself. Add `"label": "left"` if its name covers another pin. |
| Add a chapter | Add `{ "title": "", "text": "" }` to `story`. The section and its menu link appear with the first one. |
| Add a picture | Put the file in `public/art` and add `{ "image": "art/name.webp", "caption": "" }` to `gallery`. Add `"wide": true` for landscape pictures. |
| Give a place a picture on the map | Run `tools/prepare_map_art.py` on it, then set the place's `art` to `art/map/name.webp`. It stays faint until the place is visited or chosen. `artAt` (a `lat` and `lon`) moves it, and `artWidth` sets its size as a percentage of the map. |
| Add scenery to the map | Add `{ "image": "", "lat": 0, "lon": 0, "artWidth": 9 }` to a `scenery` list |
| Add a portrait | Put the file in `public/art` and set the character's `portrait` to `art/name.webp` |

## Rules

- **This file is public, even the parts the page does not show.** Add only what the players already know. Never add a hidden place, a locked entry or a hint.
- First names only. No surnames, reference photos or real-life details.
- Only obviously generated art goes here, never photographs. Leave out the character posters until their text is confirmed.
- Quinlan's own drawings are the primary reference. When one arrives, it replaces the generated portrait.
- Shrink pictures first: 720 pixels wide for portraits, 1200 for the gallery, saved as WebP.
- Always spell it Maegen.

The page asks search engines not to list it (`noindex` in `index.html`).

A character can also have an `action` picture, shown on their page: `{ "image": "", "still": "", "alt": "" }`. An animal companion can have a picture there too: run the tool with `character "Name"` and add `"companionArt": { "name": "", "alt": "" }` to their player's character. The mini-map uses it as well. One that belongs to the whole party goes in `companions` in `world.json` instead, as `{ "name": "" }`, and shows only on the mini-map.

For an animated WebP, also save one frame and name it in `portraitStill` (character) or `still` (gallery). People who prefer less motion see that instead.

## Preview and artwork

- Preview: `python3 -m http.server -d website/public`, then open `http://localhost:8000`. The box and the character pages can't be written in there. For those, run `npx wrangler dev` in this folder.
- `art/map.webp` is the painted background, with no labels or place pictures in it. The page adds the mist, pins, labels and pictures on top, so the map can change without a new painting.
- `bounds` in `world.json` says which real latitude and longitude each edge of that painting stands for. It was fitted to the painted bridges and rivers, to within about 1% of the map's width (Swan Island's lagoon is off by about 2%).
- **To use a different or larger painting**, replace `art/map.webp`, fit `bounds` to it, and update the `aspect-ratio` of `.chart` in `style.css`. Pins and pictures move by themselves.

## Hosting

`wrangler.jsonc` sets up Cloudflare hosting at `portland.ironwoodtribe.com`. In Cloudflare, connect this repository to a Worker named `portland-after-the-fall` with root directory `website`. After that, every change on `main` publishes itself.

## The play page

Everything needed to play without Discord is at `#play`, behind the family password: the latest scenes, answers, whose turn it is, the turn box, the die and alerts. `src/worker.js` posts turns to Discord, and the page stays closed until these secrets are set in Cloudflare, under the Worker's **Settings > Variables and Secrets**, each with type **Secret**:

| Name | Value |
| --- | --- |
| `DISCORD_WEBHOOK` | A webhook address made in the `#story` channel: **Edit Channel > Integrations > Webhooks** |
| `FAMILY_PASSWORD` | A phrase the family shares, at least 10 characters long |
| `SHEETS_KEY` | The long key that the program's setup makes. Without it, turns still go out but no scenes come back. |

**Never put any of them in this repository.** If one leaks, delete the webhook or change the password.

- Everyone shares one password and chooses their own character, so the box relies on the family being honest about who is who.
- Posts arrive under the character's first name, which is how the program in `dungeon-master` knows whose turn it is.
- **The die:** the Worker makes the number, posts `🎲 rolled **17** on a d20` as the character, and only then shows it to the player. The program in `dungeon-master` relies on that exact wording and decides which rolls count. Rolls it is still waiting for arrive in the table's `to_roll`, and the play page shows them to everyone below the scene.
- **Scenes:** the program sends the state of the game to `PUT /api/table` after every change and at least every 10 minutes (`dungeon-master/table.py` describes it). Only the latest is kept, in the `portland-sheets` database. It never goes in this repository, because this repository is public.
- **Mini-maps:** a round can have `maps`, one for each place the party is in. The program chooses the squares and icons, and Discord shows the same ones. The page draws the ground from a letter for each square (`GROUND` in `public/app.js`). Maps can be up to 40 squares each way. Tapping something shows how far it is from the player's own character: the program's distances (`near`) are used where it sends them, and `feet` for each square otherwise. When everyone stands in one part of a map, it opens zoomed in on them, and a button shows the whole map. That is worked out from the positions, so the program sends nothing for it.
- **Stats and packs:** the program keeps them and sends their names, limits and meanings, so the page has none of its own. Tapping one tells why it last changed, from the `last` the program sends with it, and links to that round while the program still sends it. They show on the play page, and on a character's page once the device has the family password. Nothing about them is in this repository's files for the site.
- **Buttons:** joining, starting, skipping, being away and moving on post exact texts that the program knows. They are listed as `BUTTONS` in `worker.js`.
- **Editing a turn:** players can correct their own action until the scene that uses it is being written. The site edits its own message in Discord, which the program reads afresh, so nothing else needs to know. It can't change turns typed in Discord, questions or rolls.
- **Reactions and replies:** players can react to each other's turns and questions with an emoji or a short reply. This is talk between players, so it never goes through the webhook and never counts as a turn. The site keeps it in its own database. The program copies it to Discord from `GET /api/talk`, and sends Discord's reactions and replies back as `talk` in the table.
- **Notes:** the notebook at `#notes` is part of the play page. What a character writes down in the story comes from the program, as `journal` in the table, and everyone can read it. Notes a player types themselves (`src/notes.js`) are for that player alone, for the players they choose, or for everyone on the party table. Notebooks open with the player's own secret word, the same one as on the character page, so a note sent to one player shows only once that player opens theirs. All but the ones on the party table are encrypted with `SHEETS_KEY`, so they can't be opened after a change of key. Only the ones on the party table ever leave the website.
- **Party table:** at `#chat`, also part of the play page. It shows the notes shared with everyone and the party's chat (`src/chat.js`). The program copies both to Discord's table talk from `GET /api/chat`, and sends what players type there back as `chat` in the table. None of it counts as a turn. The site keeps those Discord messages from then on, so "Show earlier messages" and the search reach further back than the newest ones the program sends. A message deleted in Discord disappears here only while it is among those newest ones. Players can fold the table away, and their device remembers it.
- **Item pictures:** `public/data/items.json` lists the pictures of things in a pack, which are in `public/art/item`. An item whose slug is in `painted` uses the picture in `art/item/painted`. Otherwise it uses its own from `pictures`, then the first match in `words`, then `other`. Without the file, packs show only words.
- **Alerts:** a player can turn on alerts for their device. They use the browser's own push service, so nobody gives an email or phone number. The alert says only that there is news. The site makes its own signing key and keeps it in the database. On an iPhone, the page must be added to the Home Screen first.
- Tests: run `npm test` in this folder.

## Character pages

Each character has a page at `#` plus their id, such as `portland.ironwoodtribe.com/#erika`. It has two parts:

- **Who you are in this world** is written by the program in `dungeon-master`, which puts it under `portraits` in `progress.json`. Until then the page shows `about` from `world.json`.
- **In your words** is written by the player on the page itself. The program reads it but never changes it. The questions are `questions` in `world.json`; the program also relies on their ids.

Players' words are kept in a Cloudflare D1 database called `portland-sheets`, not in this repository. Cloudflare makes the database on the first deploy. To save, a player types the family password and a secret word of their own. The first save locks the page to that word.

Players can also leave a private note for the dungeon master. That needs one more secret in Cloudflare, `SHEETS_KEY`: a long random key that the program's setup makes. The note is encrypted with it, and only that player and the program can read it back. Without the key, the page leaves the private note out. After a change of key, players have to write their notes again.

**If a player forgets their secret word,** open the `portland-sheets` database in Cloudflare, choose **Console**, and run this with their id:

```sql
UPDATE sheets SET hash = NULL WHERE id = 'erika';
```

The next save sets a new word. Their public words and their own notes stay, but the private note to the dungeon master has to be written again. Until the player sets a new word, anyone with the family password could set one, so do this when they're ready to.

## Using this for another campaign

Copy the `website` folder and change only these. The code in `app.js`, `worker.js` and most of `style.css` knows nothing about Portland.

| What | Where |
| --- | --- |
| Characters, places, map edges, scenery, gallery, character page questions | `public/data/world.json` |
| Pictures | `public/art`. The map background is `map.webp`, and the top picture is `party-front.webp`, with `party-front-small.webp` for phones |
| Title, introduction, "How we play" and other wording | `public/index.html` |
| Name on phones and in alerts | `public/site.webmanifest` and `public/sw.js` |
| Colors | The first lines of `public/style.css` |
| Web address, Worker name and database name | `wrangler.jsonc` |
| Story so far | Delete `public/data/progress.json` in the copy. The program starts a new one. |

Give each campaign its own webhook, password and Worker name, so players in one can't post in another.
