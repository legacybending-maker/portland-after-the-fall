// Chat on the party table. It is talk between players: it never goes through the webhook, so it is never a turn.
// The program copies it, and the notes on the table, to Discord's table talk.
import world from "../public/data/world.json" with { type: "json" };
import { answer } from "./shared.js";

const MAX_CHAT = 1000;
const SHOWN = 100;
const KEPT = 2000;
export const CHAT = "CREATE TABLE IF NOT EXISTS chat (id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, text TEXT, at INTEGER)";

export const recentChat = async env => (await env.SHEETS.prepare("SELECT id, who, text, at FROM chat ORDER BY id DESC LIMIT ?").bind(SHOWN).all()).results.reverse();

/** Adds or removes a message. table.js has already checked the family password. */
export async function addChat({ chat, character, text, id }, env) {
  if (!world.characters.some(c => c.id === character)) return answer(400, { error: "Choose who you are first." });
  if (chat === "remove") await env.SHEETS.prepare("DELETE FROM chat WHERE id = ? AND who = ?").bind(Number(id) || 0, character).run();
  else {
    const words = typeof text === "string" ? text.trim() : "";
    if (!words) return answer(400, { error: "Write something first." });
    if (words.length > MAX_CHAT) return answer(400, { error: `That’s too long. Keep it under ${MAX_CHAT} characters.` });
    await env.SHEETS.batch([
      env.SHEETS.prepare("INSERT INTO chat (who, text, at) VALUES (?, ?, ?)").bind(character, words, Math.floor(Date.now() / 1000)),
      env.SHEETS.prepare("DELETE FROM chat WHERE id <= (SELECT max(id) FROM chat) - ?").bind(KEPT),
    ]);
  }
  return answer(200, { chat: await recentChat(env) });
}
