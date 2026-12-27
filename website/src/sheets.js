// Character pages. Each player's words live in a Cloudflare D1 database, never in the repository.
// salt and hash guard the page with the player's own secret word. README.md says how to reset one.
// The private note is encrypted with SHEETS_KEY, so nobody meets it while looking at the database.
import world from "../public/data/world.json" with { type: "json" };
import { answer, familyIsOpen, isFamily, isProgram, programKey, same, tooFast } from "./shared.js";

const MAX_WORDS = 1200;
const MAX_SECRET = 2000;
const MIN_WORD = 6;
export const TABLE = "CREATE TABLE IF NOT EXISTS sheets (id TEXT PRIMARY KEY, words TEXT, secret TEXT, updated INTEGER, salt TEXT, hash TEXT)";

const bytes = text => new TextEncoder().encode(text);
const hex = buffer => [...new Uint8Array(buffer)].map(b => b.toString(16).padStart(2, "0")).join("");
const unhex = text => Uint8Array.from(text.match(/../g) || [], pair => parseInt(pair, 16));
const random = size => crypto.getRandomValues(new Uint8Array(size));
export const clean = (value, most) => (typeof value === "string" ? value.trim().slice(0, most) : "");

async function hash(word, salt) {
  const key = await crypto.subtle.importKey("raw", bytes(word), "PBKDF2", false, ["deriveBits"]);
  // Kept light: the free plan allows about 10 ms of work for each request.
  return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: bytes(salt), iterations: 10000 }, key, 256));
}

const noteKey = async env => crypto.subtle.importKey("raw", await crypto.subtle.digest("SHA-256", bytes(`note ${programKey(env)}`)), "AES-GCM", false, ["encrypt", "decrypt"]);

export async function lockNote(env, id, text) {
  if (!text) return "";
  const iv = random(12);
  return `${hex(iv)}.${hex(await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: bytes(id) }, await noteKey(env), bytes(text)))}`;
}

/** The note as text, or undefined when it was locked with an older key. */
export async function openNote(env, id, stored) {
  if (!stored) return "";
  const [iv, data] = stored.split(".").map(unhex);
  try {
    return new TextDecoder().decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv, additionalData: bytes(id) }, await noteKey(env), data));
  } catch { return undefined; }
}

/** Everyone may read the words. The private notes go only to the dungeon master program, with its key. */
export async function list(request, env) {
  const program = await isProgram(request, env);
  if (request.headers.has("Authorization") && !program) return answer(401, { error: "Wrong key." });
  const sheets = {};
  if (env.SHEETS) {
    await env.SHEETS.prepare(TABLE).run();
    const { results } = await env.SHEETS.prepare("SELECT id, words, secret, updated FROM sheets").all();
    for (const row of results) {
      sheets[row.id] = { words: JSON.parse(row.words), updated: row.updated };
      if (program) sheets[row.id].secret = await openNote(env, row.id, row.secret);
    }
  }
  return answer(200, { open: Boolean(env.SHEETS) && familyIsOpen(env), sheets });
}

/** Checks a player's own secret word. A character without one yet gets a fresh salt, ready to be claimed. */
export async function enter(env, who, given) {
  const word = clean(given, 200);
  if (word.length < MIN_WORD) return { refused: answer(400, { error: `Your own secret word needs at least ${MIN_WORD} characters.` }) };
  await env.SHEETS.prepare(TABLE).run();
  const row = await env.SHEETS.prepare("SELECT * FROM sheets WHERE id = ?").bind(who.id).first();
  const salt = row?.hash ? row.salt : hex(random(16));
  const hashed = await hash(word, salt);
  if (row?.hash && !(await same(hashed, row.hash))) return { refused: wrongWord(who) };
  return { row, salt, hashed };
}
export const wrongWord = who => answer(403, { error: `That isn’t ${who.name}’s secret word.` });

/** Opens a page for editing, or saves it. The first save locks the page to that player's own word. */
export async function edit(request, env) {
  if (!env.SHEETS || !familyIsOpen(env)) return answer(503, { error: "Character pages can’t be changed yet." });
  if (await tooFast(request, env)) return answer(429, { error: "That was a lot of tries. Wait a minute and try again." });
  let body;
  try { body = await request.json(); } catch { body = null; }
  if (!body || typeof body !== "object") return answer(400, { error: "That didn’t arrive in one piece. Try again." });
  if (!(await isFamily(body.password, env))) return answer(401, { error: "That isn’t the family password." });
  const who = world.characters.find(c => c.id === body.character);
  if (!who) return answer(400, { error: "There’s no such character." });
  const { refused, row, salt, hashed } = await enter(env, who, body.word);
  if (refused) return refused;
  const notes = programKey(env) !== "";

  if (body.action !== "save") {
    // An unlocked page may hold a note from before it was reset. Never show that one.
    const secret = notes && row?.hash ? await openNote(env, who.id, row.secret) || "" : "";
    return answer(200, { claimed: Boolean(row?.hash), notes, words: row ? JSON.parse(row.words) : {}, secret });
  }

  const words = Object.fromEntries(world.questions.map(q => [q.id, clean(body.words?.[q.id], MAX_WORDS)]));
  // With no key there's nowhere safe for a note, so leave any stored one alone.
  const secret = notes ? await lockNote(env, who.id, clean(body.secret, MAX_SECRET)) : row?.hash ? row.secret : "";
  // The WHERE stops two people from both claiming the same page.
  const saved = await env.SHEETS.prepare(`INSERT INTO sheets (id, words, secret, updated, salt, hash) VALUES (?, ?, ?, ?, ?, ?)
    ON CONFLICT (id) DO UPDATE SET words = excluded.words, secret = excluded.secret, updated = excluded.updated, salt = excluded.salt, hash = excluded.hash
    WHERE sheets.hash IS NULL OR sheets.hash = excluded.hash RETURNING id`)
    .bind(who.id, JSON.stringify(words), secret, Math.floor(Date.now() / 1000), salt, hashed).first();
  return saved ? answer(200, { ok: true, words }) : wrongWord(who);
}
