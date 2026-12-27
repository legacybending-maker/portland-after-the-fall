// Serves the site and passes "What do you do?" posts to the family's Discord.
// Character pages are in sheets.js, players' own notes in notes.js, the party's chat in
// chat.js and the play page in table.js. These secrets live only in Cloudflare:
// FAMILY_PASSWORD, DISCORD_WEBHOOK and SHEETS_KEY.
import world from "../public/data/world.json" with { type: "json" };
import { answer, familyIsOpen, isFamily, tooFast } from "./shared.js";
import * as sheets from "./sheets.js";
import * as notes from "./notes.js";
import * as table from "./table.js";

const MAX_TEXT = 1500; // Discord allows 2000 characters
const WEBHOOK = /^https:\/\/(?:\w+\.)?discord(?:app)?\.com\/api\/(?:v\d+\/)?webhooks\/\d+\/[\w-]+$/;

const webhook = env => (env.DISCORD_WEBHOOK || "").trim();
const ready = env => WEBHOOK.test(webhook(env)) && familyIsOpen(env);

/** The dungeon master reads "?" as a question and skips "!" and "(", so an action must not start with them.
 *  Nor may it start with the die, which marks a real roll. */
export function toMessage(kind, text) {
  if (kind === "ask") return "? " + text.replace(/^[?\s]+/, "");
  return /^(?:[!?(]|🎲)/u.test(text) ? "– " + text : text;
}

/** The dungeon master program looks for exactly this wording. */
export const rollMessage = n => `🎲 rolled **${n}** on a d20`;

/** Buttons on the play page. The program knows these exact texts. */
const BUTTONS = { join: "👋 joined the game", start: "!start", go: "!go", skip: "!skip", away: "!away", wait: "!wait", around: "!around" };

/** A fair 1 to 20. Bytes of 240 and up are thrown away, since they would favor low numbers. */
export function d20() {
  const byte = new Uint8Array(1);
  do crypto.getRandomValues(byte); while (byte[0] >= 240);
  return byte[0] % 20 + 1;
}

async function act(request, env) {
  if (!ready(env)) return answer(503, { error: "The box isn’t connected to Discord yet." });
  if (await tooFast(request, env)) return answer(429, { error: "That was a lot of tries. Wait a minute and send it again." });

  let body;
  try { body = await request.json(); } catch { body = null; }
  if (!body || typeof body !== "object") return answer(400, { error: "That didn’t arrive in one piece. Try again." });
  if (!(await isFamily(body.password, env))) return answer(401, { error: "That isn’t the family password." });
  const who = world.characters.find(c => c.id === body.character);
  if (who && body.kind === "edit") return edit(body, who, env);
  const roll = body.kind === "roll" ? d20() : 0;
  const button = Object.hasOwn(BUTTONS, body.kind) ? BUTTONS[body.kind] : "";
  const text = roll ? rollMessage(roll) : button || String(body.text || "").trim();
  if (!who) return answer(400, { error: "Choose who you are first." });
  if (!text.replace(/^[?\s]+/, "")) return answer(400, { error: "Write something first." });
  if (text.length > MAX_TEXT) return answer(400, { error: `That’s too long. Keep it under ${MAX_TEXT} characters.` });

  const portrait = who.portraitStill || who.portrait;
  let sent;
  try {
    sent = await fetch(webhook(env) + "?wait=true", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: who.name, // the dungeon master matches this to the player
        content: roll || button ? text : toMessage(body.kind, text),
        avatar_url: portrait ? new URL("/" + portrait, request.url).href : undefined,
        allowed_mentions: { parse: [] },
      }),
    });
  } catch { sent = null; }
  if (!sent || !sent.ok) {
    console.error("Discord answered", sent ? sent.status : "nothing");
    return answer(502, { error: roll ? "Discord didn’t take the roll, so it doesn’t count. Try again in a minute."
      : "Discord didn’t take it. Your words are still here, so try again in a minute." });
  }
  if (roll) return answer(200, { ok: true, roll });
  const { id } = await sent.json().catch(() => ({})); // lets the page offer to correct it straight away
  return answer(200, { ok: true, id });
}

const DISCORD_DOWN = "Discord didn’t take the change. Try again in a minute.";
const TOO_LATE = "The scene that uses this turn is already being written, so it can’t change now. Put the correction in your next turn.";

/** Corrects a turn by editing its Discord message, which the program reads afresh until it writes the scene. */
async function edit({ id, text }, who, env) {
  const words = typeof text === "string" ? text.trim() : "";
  if (!/^\d{15,20}$/.test(id)) return answer(400, { error: "That turn can’t be changed." });
  if (!words) return answer(400, { error: "Write something first." });
  if (words.length > MAX_TEXT) return answer(400, { error: `That’s too long. Keep it under ${MAX_TEXT} characters.` });
  const message = `${webhook(env)}/messages/${id}`;
  // A webhook only finds its own messages, and each carries the character's name.
  const found = await fetch(message).catch(() => null);
  if (found?.status === 404) return answer(400, { error: "This turn was typed in Discord, so change it there." });
  const old = found?.ok ? await found.json().catch(() => null) : null;
  if (!old) return answer(502, { error: DISCORD_DOWN });
  if (old.author?.username !== who.name) return answer(403, { error: `Only ${old.author?.username || "its player"} can change that turn.` });
  // Anything an action can't start with is a question, a roll or a button.
  if (old.content !== toMessage("do", old.content) || Object.values(BUTTONS).includes(old.content)) return answer(400, { error: "Only actions can be changed." });
  if (!(await table.stillOpen(env, id))) return answer(409, { error: TOO_LATE });
  const content = toMessage("do", words);
  const sent = await fetch(message, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content, allowed_mentions: { parse: [] } }),
  }).catch(() => null);
  if (!sent?.ok) {
    console.error("Discord answered an edit with", sent ? sent.status : "nothing");
    return answer(502, { error: DISCORD_DOWN });
  }
  return answer(200, { ok: true, text: content });
}

export default {
  async fetch(request, env, ctx) {
    const { pathname } = new URL(request.url);
    const route = `${request.method} ${pathname}`;
    if (route === "GET /api/act") return answer(200, { ready: ready(env) });
    if (route === "POST /api/act") return act(request, env);
    if (route === "GET /api/sheets") return sheets.list(request, env);
    if (route === "POST /api/sheet") return sheets.edit(request, env);
    if (route === "POST /api/notes") return notes.handle(request, env);
    if (route === "PUT /api/table") return table.put(request, env, ctx);
    if (route === "POST /api/table") return table.read(request, env);
    if (route === "GET /api/talk") return table.talkFor(request, env);
    if (route === "GET /api/chat") return table.chatFor(request, env);
    if (!pathname.startsWith("/api/")) return env.ASSETS.fetch(request);
    return answer(404, { error: "Nothing here." });
  },
};
