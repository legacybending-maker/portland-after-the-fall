# Campaign website

A public page for *Portland After the Fall*: the world, a map, the party, and later the story and gallery. It is plain files with nothing to build, so any web host can serve the `public` folder.

## What changes during the game

Everything lives in [`public/data/world.json`](public/data/world.json). No other file needs editing.

| To do this | Change this |
| --- | --- |
| Keep a place in full color | Set its `visited` to `true` |
| Add a place the party found | Add an entry to `places` with a `name`, `about`, `lat` and `lon`. The pin lands in the right spot by itself. Add `"label": "left"` if its name covers another pin. |
| Add a chapter | Add `{ "title": "", "text": "" }` to `story`. The section and its menu link appear with the first one. |
| Add a picture | Put the file in `public/art` and add `{ "image": "art/name.webp", "caption": "" }` to `gallery`. Add `"wide": true` for landscape pictures. |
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

- Preview: `python3 -m http.server -d website/public`, then open `http://localhost:8000`.
- The bridge and both maps are drawn by `python3 website/tools/make_art.py`. The map is plotted from approximate real coordinates and simplified.

## Hosting

`wrangler.jsonc` sets up Cloudflare static hosting at `portland.ironwoodtribe.com`. In Cloudflare, connect this repository to a Worker named `portland-after-the-fall` with root directory `website`. After that, every change on `main` publishes itself.
