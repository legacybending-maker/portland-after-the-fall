// Notes that players type for themselves. A note is its writer's alone, or sent to chosen players, or on the party
// table for everyone. Notebooks open with the same secret word as the character page. Only a note on the party table ever goes to the program, which copies it to Discord.
// Private ones are encrypted with SHEETS_KEY, so nobody meets them while looking at the database.
import world from "../public/data/world.json" with { type: "json" };
import { answer, familyIsOpen, isFamily, programKey, tooFast } from "./shared.js";
import { clean, enter, lockNote, openNote, wrongWord } from "./sheets.js";

const MAX_NOTE = 2000;
const MAX_NOTES = 200; // for each character
export const NOTES = "CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, text TEXT, shared INTEGER, at INTEGER)";
export const SENT = "CREATE TABLE IF NOT EXISTS sent (n INTEGER PRIMARY KEY AUTOINCREMENT, note INTEGER, who TEXT)";

/** What everyone with the family password may read. */
export const sharedNotes = async env => (await env.SHEETS.prepare("SELECT id, who, text, at FROM notes WHERE shared = 1 ORDER BY id DESC").all()).results;

/** The newest private note sent to each character, so the page can say there's one without showing it. */
export const mail = async env => Object.fromEntries((await env.SHEETS.prepare("SELECT who, max(n) AS n FROM sent GROUP BY who").all()).results.map(x => [x.who, x.n]));

const label = id => `notes ${id}`; // ties the encryption to one character

async function mine(env, who) {
  const { results } = await env.SHEETS.prepare("SELECT id, text, shared, at FROM notes WHERE who = ? ORDER BY id DESC").bind(who.id).all();
  const sent = (await env.SHEETS.prepare("SELECT note, sent.who FROM sent JOIN notes ON notes.id = note WHERE notes.who = ? ORDER BY n").bind(who.id).all()).results;
  return Promise.all(results.map(async n => {
    const text = n.shared ? n.text : await openNote(env, label(who.id), n.text);
    return { id: n.id, at: n.at, to: n.shared ? "party" : sent.filter(s => s.note === n.id).map(s => s.who), text: text ?? "", ...(text === undefined && { lost: true }) };
  }));
}

async function received(env, who) {
  const { results } = await env.SHEETS.prepare("SELECT id, notes.who, text, at FROM sent JOIN notes ON notes.id = note WHERE sent.who = ? ORDER BY n DESC").bind(who.id).all();
  const opened = await Promise.all(results.map(async n => ({ ...n, text: await openNote(env, label(n.who), n.text) })));
  return opened.filter(n => n.text !== undefined);
}

/** Opens, claims, saves or deletes. Every answer holds the notebook as it is now. */
export async function handle(request, env) {
  if (!env.SHEETS || !familyIsOpen(env) || !programKey(env)) return answer(503, { error: "Notes aren’t open yet." });
  if (await tooFast(request, env)) return answer(429, { error: "That was a lot at once. Wait a minute and try again." });
  const body = await request.json().catch(() => null);
  if (!body || typeof body !== "object") return answer(400, { error: "That didn’t arrive in one piece. Try again." });
  if (!(await isFamily(body.password, env))) return answer(401, { error: "That isn’t the family password." });
  const who = world.characters.find(c => c.id === body.character);
  if (!who) return answer(400, { error: "Choose who you are first." });
  const { refused, row, salt, hashed } = await enter(env, who, body.word);
  if (refused) return refused;
  await env.SHEETS.batch([NOTES, SENT].map(sql => env.SHEETS.prepare(sql)));

  // Nobody has this character's word yet, so there may be notes from before a reset. Show them only once it's claimed.
  if (!row?.hash) {
    if (body.action !== "claim") return answer(200, { claimed: false });
    // The WHERE stops two people from both claiming the same character. An old private note to the dungeon master goes, as on the character page.
    const claimed = await env.SHEETS.prepare(`INSERT INTO sheets (id, words, secret, updated, salt, hash) VALUES (?, '{}', '', 0, ?, ?)
      ON CONFLICT (id) DO UPDATE SET secret = '', salt = excluded.salt, hash = excluded.hash WHERE sheets.hash IS NULL RETURNING id`).bind(who.id, salt, hashed).first();
    if (!claimed) return wrongWord(who);
  }

  const id = Number.isInteger(body.id) ? body.id : 0;
  if (body.action === "save") {
    const text = clean(body.text, Infinity);
    if (!text) return answer(400, { error: "Write something first." });
    if (text.length > MAX_NOTE) return answer(400, { error: `That’s too long. Keep it under ${MAX_NOTE} characters.` });
    if (!id) {
      const { count } = await env.SHEETS.prepare("SELECT count(*) AS count FROM notes WHERE who = ?").bind(who.id).first();
      if (count >= MAX_NOTES) return answer(400, { error: `That’s ${MAX_NOTES} notes, which is all the notebook holds. Delete an old one first.` });
    }
    const shared = body.to === "party", given = Array.isArray(body.to) ? body.to : [];
    const readers = world.characters.map(c => c.id).filter(c => c !== who.id && given.includes(c));
    const kept = shared ? text : await lockNote(env, label(who.id), text), at = Math.floor(Date.now() / 1000);
    const saved = id
      ? await env.SHEETS.prepare("UPDATE notes SET text = ?, shared = ?, at = ? WHERE id = ? AND who = ? RETURNING id").bind(kept, Number(shared), at, id, who.id).first()
      : await env.SHEETS.prepare("INSERT INTO notes (who, text, shared, at) VALUES (?, ?, ?, ?) RETURNING id").bind(who.id, kept, Number(shared), at).first();
    if (!saved) return answer(404, { error: "That note was deleted on another device. Your words are still here, so save them as a new note." });
    // Sent afresh each time, so a changed note counts as news to its readers.
    await env.SHEETS.batch([env.SHEETS.prepare("DELETE FROM sent WHERE note = ?").bind(saved.id),
      ...readers.map(c => env.SHEETS.prepare("INSERT INTO sent (note, who) VALUES (?, ?)").bind(saved.id, c))]);
  } else if (body.action === "delete") {
    const gone = await env.SHEETS.prepare("DELETE FROM notes WHERE id = ? AND who = ? RETURNING id").bind(id, who.id).first();
    if (gone) await env.SHEETS.prepare("DELETE FROM sent WHERE note = ?").bind(id).run();
  }
  return answer(200, { claimed: true, notes: await mine(env, who), received: await received(env, who) });
}
