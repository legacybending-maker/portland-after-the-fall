// Notes that players type for themselves. They are private unless shared with the party, and open with
// the same secret word as the character page. Neither the program nor Discord ever gets them.
// Private ones are encrypted with SHEETS_KEY, so nobody meets them while looking at the database.
import world from "../public/data/world.json" with { type: "json" };
import { answer, familyIsOpen, isFamily, programKey, tooFast } from "./shared.js";
import { clean, enter, lockNote, openNote, wrongWord } from "./sheets.js";

const MAX_NOTE = 2000;
const MAX_NOTES = 200; // for each character
export const NOTES = "CREATE TABLE IF NOT EXISTS notes (id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, text TEXT, shared INTEGER, at INTEGER)";

/** What everyone with the family password may read. */
export const sharedNotes = async env => (await env.SHEETS.prepare("SELECT id, who, text, at FROM notes WHERE shared = 1 ORDER BY id DESC").all()).results;

const label = who => `notes ${who.id}`; // ties the encryption to one character

async function mine(env, who) {
  const { results } = await env.SHEETS.prepare("SELECT id, text, shared, at FROM notes WHERE who = ? ORDER BY id DESC").bind(who.id).all();
  return Promise.all(results.map(async n => {
    const text = n.shared ? n.text : await openNote(env, label(who), n.text);
    return { id: n.id, at: n.at, shared: Boolean(n.shared), text: text ?? "", ...(text === undefined && { lost: true }) };
  }));
}

/** Lists, saves or deletes a player's notes. Every answer holds the list as it is now. */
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
  await env.SHEETS.prepare(NOTES).run();

  // Nobody has this character's word yet, so there may be notes from before a reset. Show them only once it's claimed.
  if (!row?.hash && body.action !== "save") return answer(200, { claimed: false, notes: [] });

  const id = Number.isInteger(body.id) ? body.id : 0;
  if (body.action === "save") {
    const text = clean(body.text, Infinity);
    if (!text) return answer(400, { error: "Write something first." });
    if (text.length > MAX_NOTE) return answer(400, { error: `That’s too long. Keep it under ${MAX_NOTE} characters.` });
    if (!id) {
      const { count } = await env.SHEETS.prepare("SELECT count(*) AS count FROM notes WHERE who = ?").bind(who.id).first();
      if (count >= MAX_NOTES) return answer(400, { error: `That’s ${MAX_NOTES} notes, which is all the notebook holds. Delete an old one first.` });
    }
    if (!row?.hash) {
      // The WHERE stops two people from both claiming the same character. An old private note to the dungeon master goes, as on the character page.
      const claimed = await env.SHEETS.prepare(`INSERT INTO sheets (id, words, secret, updated, salt, hash) VALUES (?, '{}', '', 0, ?, ?)
        ON CONFLICT (id) DO UPDATE SET secret = '', salt = excluded.salt, hash = excluded.hash WHERE sheets.hash IS NULL RETURNING id`).bind(who.id, salt, hashed).first();
      if (!claimed) return wrongWord(who);
    }
    const shared = body.shared === true, kept = shared ? text : await lockNote(env, label(who), text), at = Math.floor(Date.now() / 1000);
    const saved = id
      ? await env.SHEETS.prepare("UPDATE notes SET text = ?, shared = ?, at = ? WHERE id = ? AND who = ? RETURNING id").bind(kept, Number(shared), at, id, who.id).first()
      : await env.SHEETS.prepare("INSERT INTO notes (who, text, shared, at) VALUES (?, ?, ?, ?) RETURNING id").bind(who.id, kept, Number(shared), at).first();
    if (!saved) return answer(404, { error: "That note was deleted on another device. Your words are still here, so save them as a new note." });
  } else if (body.action === "delete") {
    await env.SHEETS.prepare("DELETE FROM notes WHERE id = ? AND who = ?").bind(id, who.id).run();
  }
  return answer(200, { claimed: true, notes: await mine(env, who) });
}
