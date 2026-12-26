// Serves the site and passes "What do you do?" posts to the family's Discord.
// Two secrets live only in Cloudflare: FAMILY_PASSWORD and DISCORD_WEBHOOK.
import world from "../public/data/world.json" with { type: "json" };

const MAX_TEXT = 1500; // Discord allows 2000 characters
const MIN_PASSWORD = 10;
const WEBHOOK = /^https:\/\/(?:\w+\.)?discord(?:app)?\.com\/api\/(?:v\d+\/)?webhooks\/\d+\/[\w-]+$/;

const answer = (status, body) => Response.json(body, { status, headers: { "Cache-Control": "no-store" } });

const webhook = env => (env.DISCORD_WEBHOOK || "").trim();
const password = env => (env.FAMILY_PASSWORD || "").trim();
const ready = env => WEBHOOK.test(webhook(env)) && password(env).length >= MIN_PASSWORD;

/** Compares digests, so the time taken says nothing about the password. */
async function same(a, b) {
  const digest = async s => new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  const [x, y] = await Promise.all([digest(a), digest(b)]);
  return x.reduce((diff, byte, i) => diff | (byte ^ y[i]), 0) === 0;
}

/** The dungeon master reads "?" as a question and skips "!" and "(", so an action must not start with them. */
export function toMessage(kind, text) {
  if (kind === "ask") return "? " + text.replace(/^[?\s]+/, "");
  return /^[!?(]/.test(text) ? "– " + text : text;
}

async function act(request, env) {
  if (!ready(env)) return answer(503, { error: "The box isn’t connected to Discord yet." });
  const { success } = await env.LIMIT.limit({ key: request.headers.get("CF-Connecting-IP") || "unknown" });
  if (!success) return answer(429, { error: "That was a lot of tries. Wait a minute and send it again." });

  let body;
  try { body = await request.json(); } catch { body = null; }
  if (!body || typeof body !== "object") return answer(400, { error: "That didn’t arrive in one piece. Try again." });
  if (!(await same(String(body.password || "").trim(), password(env)))) {
    return answer(401, { error: "That isn’t the family password." });
  }
  const who = world.characters.find(c => c.id === body.character);
  const text = String(body.text || "").trim();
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
        content: toMessage(body.kind, text),
        avatar_url: portrait ? new URL("/" + portrait, request.url).href : undefined,
        allowed_mentions: { parse: [] },
      }),
    });
  } catch { sent = null; }
  if (!sent || !sent.ok) {
    console.error("Discord answered", sent ? sent.status : "nothing");
    return answer(502, { error: "Discord didn’t take it. Your words are still here, so try again in a minute." });
  }
  return answer(200, { ok: true });
}

export default {
  async fetch(request, env) {
    if (new URL(request.url).pathname !== "/api/act") return env.ASSETS.fetch(request);
    if (request.method === "GET") return answer(200, { ready: ready(env) });
    if (request.method === "POST") return act(request, env);
    return answer(405, { error: "Not that way." });
  },
};
