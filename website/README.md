# Campaign website

A public page for *Portland After the Fall*: the world, a zoomable map, the party, the gallery and later the story. It also has a "What do you do?" box that sends a player's turn to Discord. There is nothing to build.

## What changes during the game

The dungeon master program writes `public/data/progress.json` after each round: story chapters, places the party has visited, and new places it found. The page adds those to `world.json`. **Don't edit `progress.json` by hand**, because the program replaces it. The page works without it.

To give a new place from `progress.json` a picture, run `tools/prepare_map_art.py picture.png ID` with the place's `id`. The page finds `art/map/ID.webp` by itself.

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

For an animated WebP, also save one frame and name it in `portraitStill` (character) or `still` (gallery). People who prefer less motion see that instead.

## Preview and artwork

- Preview: `python3 -m http.server -d website/public`, then open `http://localhost:8000`. The box stays closed there.
- The bridge and both maps are drawn by `python3 website/tools/make_art.py`. The map is plotted from approximate real coordinates and simplified.

## Hosting

`wrangler.jsonc` sets up Cloudflare hosting at `portland.ironwoodtribe.com`. In Cloudflare, connect this repository to a Worker named `portland-after-the-fall` with root directory `website`. After that, every change on `main` publishes itself.

## The "What do you do?" box

`src/worker.js` checks the family password and posts to Discord. The box stays closed until both secrets are set in Cloudflare, under the Worker's **Settings > Variables and Secrets**, each with type **Secret**:

| Name | Value |
| --- | --- |
| `DISCORD_WEBHOOK` | A webhook address made in the `#story` channel: **Edit Channel > Integrations > Webhooks** |
| `FAMILY_PASSWORD` | A phrase the family shares, at least 10 characters long |

**Never put either one in this repository.** If one leaks, delete the webhook or change the password.

- Everyone shares one password and chooses their own character, so the box relies on the family being honest about who is who.
- Posts arrive under the character's first name, which is how the program in `dungeon-master` knows whose turn it is.
- **The die:** the Worker makes the number, posts `🎲 rolled **17** on a d20` as the character, and only then shows it to the player. The program in `dungeon-master` relies on that exact wording and decides which rolls count.
- Tests: `node --experimental-default-type=module --test website/src/worker.test.js`

## Using this for another campaign

Copy the `website` folder and change only these. The code in `app.js`, `worker.js` and most of `style.css` knows nothing about Portland.

| What | Where |
| --- | --- |
| Characters, places, map edges, scenery, gallery | `public/data/world.json` |
| Pictures | `public/art`. The two map backgrounds are `map-old.svg` and `map-found.svg`, and the top picture is `hero.svg` |
| Title, introduction, "How we play" and other wording | `public/index.html` |
| Colors | The first lines of `public/style.css` |
| Web address and Worker name | `wrangler.jsonc` |
| Story so far | Delete `public/data/progress.json` in the copy. The program starts a new one. |

Give each campaign its own webhook, password and Worker name, so players in one can't post in another.
