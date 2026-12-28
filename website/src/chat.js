// Chat on the party table. It is talk between players: it never goes through the webhook, so it is never a turn.
// The program copies it, and the notes on the table, to Discord's table talk. What players type there comes back
// with the table, newest only, and is kept here so that the page can show and search older messages too.
import world from "../public/data/world.json" with { type: "json" };
import { answer } from "./shared.js";

const MAX_CHAT = 1000;
const SHOWN = 100;
const KEPT = 2000;
const PAGE = 30;
const MAX_WORDS = 100;
export const CHAT = "CREATE TABLE IF NOT EXISTS chat (id INTEGER PRIMARY KEY AUTOINCREMENT, who TEXT, text TEXT, at INTEGER)";
export const DISCORD = "CREATE TABLE IF NOT EXISTS discord (id TEXT PRIMARY KEY, who TEXT, text TEXT, at INTEGER)";
const PARTY = `SELECT * FROM (SELECT id, who, text, at, 'chat' AS kind FROM chat UNION ALL SELECT id, who, text, at, 'note' FROM notes WHERE shared = 1
  UNION ALL SELECT id, who, text, at, 'discord' FROM discord) WHERE at <= ? ORDER BY at DESC, id DESC`;

export const recentChat = async env => (await env.SHEETS.prepare("SELECT id, who, text, at FROM chat ORDER BY id DESC LIMIT ?").bind(SHOWN).all()).results.reverse();

const simple = text => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** The party table: chat, shared notes and Discord's messages together, oldest first. Words find only messages that hold them all, in the text or the name. */
export async function party(env, { words = "", before } = {}) {
  const sought = simple(String(words).slice(0, MAX_WORDS)).split(/\s+/).filter(Boolean);
  const until = Number.isInteger(before) ? before : Number.MAX_SAFE_INTEGER;
  // One more than a page, to know whether there are earlier ones. Those from the very second of `before` come again, so none is skipped.
  let { results } = await env.SHEETS.prepare(sought.length ? PARTY : `${PARTY} LIMIT ${PAGE + 1}`).bind(until).all();
  if (sought.length) {
    const names = Object.fromEntries(world.characters.map(c => [c.id, c.name]));
    results = results.filter(x => { const all = simple(`${names[x.who] || ""} ${x.text}`); return sought.every(w => all.includes(w)); });
  }
  return { chat: results.slice(0, PAGE).reverse(), earlier: results.length > PAGE };
}

/** Keeps Discord's newest messages, and follows edits and deletions among them. Older ones have only left the list, so they stay. */
export async function keepDiscord(env, listed) {
  const said = listed.filter(x => typeof x?.id === "string" && typeof x.text === "string" && Number.isInteger(x.at) && world.characters.some(c => c.id === x.who));
  if (!said.length) return;
  const { results } = await env.SHEETS.prepare("SELECT id, text FROM discord WHERE at >= ?").bind(Math.min(...said.map(x => x.at))).all();
  const known = new Map(results.map(x => [x.id, x.text])), here = new Set(said.map(x => x.id));
  const changes = [
    ...[...known.keys()].filter(id => !here.has(id)).map(id => env.SHEETS.prepare("DELETE FROM discord WHERE id = ?").bind(id)),
    ...said.filter(x => known.get(x.id) !== x.text).map(x => env.SHEETS.prepare("INSERT INTO discord (id, who, text, at) VALUES (?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET text = excluded.text").bind(x.id, x.who, x.text, x.at)),
  ];
  if (changes.length) await env.SHEETS.batch(changes);
}

/** Adds or removes a message. table.js has already checked the family password. */
export async function addChat({ chat, character, text, id, words, before }, env) {
  if (chat === "find") return answer(200, await party(env, { words, before }));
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
  return answer(200, await party(env));
}
