// The play page. The dungeon master program sends the state of the game here, and players
// read it with the family password. Only the latest state is kept, in the D1 database.
import world from "../public/data/world.json" with { type: "json" };
import { answer, familyIsOpen, isFamily, isProgram } from "./shared.js";
import { CHAT, DISCORD, addChat, keepDiscord, party, recentChat } from "./chat.js";
import { NOTES, SENT, mail, sharedNotes } from "./notes.js";

const MAX_TABLE = 400_000;
const MAX_ALERTS = 8; // devices for each character
const MAX_REPLY = 300;
const MAX_REPLIES = 40; // under one turn or question
const TALK_KEPT = 60 * 24 * 3600; // seconds
export const EMOJI = ["❤️", "😂", "👏", "😮", "🔥", "😢"];
const TABLES = [
  "CREATE TABLE IF NOT EXISTS kept (id TEXT PRIMARY KEY, value TEXT, at INTEGER)",
  "CREATE TABLE IF NOT EXISTS alerts (endpoint TEXT PRIMARY KEY, who TEXT, at INTEGER)",
  "CREATE TABLE IF NOT EXISTS talk (n INTEGER PRIMARY KEY AUTOINCREMENT, target TEXT, who TEXT, emoji TEXT, text TEXT, gone INTEGER, at INTEGER)",
  NOTES,
  SENT,
  CHAT,
  DISCORD,
];
// Alerts are only ever sent to the browser makers' own push services.
const PUSH = /^https:\/\/(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|(?:[\w-]+\.)*push\.apple\.com|(?:[\w-]+\.)*notify\.windows\.com)\//;

const seconds = () => Math.floor(Date.now() / 1000);
const prepare = env => env.SHEETS.batch(TABLES.map(sql => env.SHEETS.prepare(sql)));
const recall = (env, id) => env.SHEETS.prepare("SELECT value, at FROM kept WHERE id = ?").bind(id).first();
const store = (env, id, value) => env.SHEETS.prepare("INSERT INTO kept (id, value, at) VALUES (?, ?, ?) ON CONFLICT (id) DO UPDATE SET value = excluded.value, at = excluded.at")
  .bind(id, value, seconds()).run();

const list = value => (Array.isArray(value) ? value : []);
const last = table => list(table?.rounds).at(-1) || {};
const answered = table => list(table?.rounds).flatMap(r => list(r?.answers).filter(a => a?.answer).map(a => ({ ...a, key: JSON.stringify([r.number, a]) })));

/** Whose phones should buzz: everyone for a new scene, else those with a new answer or a roll to make. */
export function newsFor(before, after) {
  if (last(after).scene && last(after).scene !== last(before).scene) return world.characters.map(c => c.id);
  const known = new Set(answered(before).map(a => a.key));
  const asked = answered(after).filter(a => !known.has(a.key)).flatMap(a => list(a.asked).map(q => q?.who));
  const rolls = Object.keys(after?.to_roll || {}).filter(id => !(id in (before?.to_roll || {})));
  return [...new Set([...asked, ...rolls])];
}

/** The program's side. */
export async function put(request, env, ctx) {
  if (!env.SHEETS) return answer(503, { error: "No database." });
  if (!(await isProgram(request, env))) return answer(401, { error: "Wrong key." });
  const text = await request.text();
  if (text.length > MAX_TABLE) return answer(413, { error: "Too long." });
  let table;
  try { table = JSON.parse(text); } catch { table = null; }
  if (!table || typeof table !== "object" || !Array.isArray(table.rounds)) return answer(400, { error: "That isn’t a table." });
  await prepare(env);
  const old = await recall(env, "table");
  await store(env, "table", text);
  await keepDiscord(env, list(table.chat));
  const news = old ? newsFor(JSON.parse(old.value), table) : [];
  if (news.length) ctx.waitUntil(alert(env, news, new URL(request.url).origin));
  return answer(200, { ok: true });
}

const UNREAD = 3600; // seconds a turn may take to show up on the table

/** Whether a turn can still change: not once the scene that uses it is being written. */
export async function stillOpen(env, id) {
  if (!env.SHEETS) return true;
  await prepare(env);
  const table = JSON.parse((await recall(env, "table"))?.value || "null");
  const has = round => list(round?.turns).some(t => t?.id === id);
  if (has(last(table))) return !table.writing;
  // One the program hasn't read yet counts for the next scene. Discord's ids hold the time a message was sent.
  return !list(table?.rounds).some(has) && Date.now() - Number((BigInt(id) >> 22n) + 1420070400000n) < UNREAD * 1000;
}

/** The players' side. */
export async function read(request, env) {
  if (!env.SHEETS || !familyIsOpen(env)) return answer(503, { error: "The table isn’t open yet." });
  // A family shares one address and every open page asks regularly, so this limit is looser than the others.
  const { success } = await env.READS.limit({ key: request.headers.get("CF-Connecting-IP") || "unknown" });
  if (!success) return answer(429, { error: "Too many tries. Wait a minute." });
  const body = await request.json().catch(() => null);
  if (!(await isFamily(body?.password, env))) return answer(401, { error: "That isn’t the family password." });
  await prepare(env);
  if (body.alerts) return subscribe(body, env);
  if (body.talk) return addTalk(body, env);
  if (body.chat) return addChat(body, env);
  const [kept, keys, talk, sent, { chat, earlier }] = await Promise.all([recall(env, "table"), alertKeys(env), shownTalk(env), mail(env), party(env)]);
  return answer(200, { now: seconds(), heard: kept?.at || 0, table: kept ? JSON.parse(kept.value) : null, talk, mail: sent, chat, earlier, emoji: EMOJI, alertKey: keys.public });
}

/** Reactions and replies between players. They are table talk: they never go through the webhook, so they are never turns. */
const shownTalk = async env => (await env.SHEETS.prepare("SELECT target AS \"to\", who, emoji, text FROM talk WHERE gone = 0 ORDER BY n").all()).results;

async function addTalk({ talk, to, character, emoji, text, on }, env) {
  if (!world.characters.some(c => c.id === character)) return answer(400, { error: "Choose who you are first." });
  const table = JSON.parse((await recall(env, "table"))?.value || "null");
  const known = list(table?.rounds).some(r => [...list(r?.turns), ...list(r?.answers).flatMap(a => list(a?.asked))].some(t => t?.id && t.id === to));
  if (!known) return answer(400, { error: "That turn isn’t on the table any more." });
  const add = (emoji, text, gone) => env.SHEETS.prepare("INSERT INTO talk (target, who, emoji, text, gone, at) VALUES (?, ?, ?, ?, ?, ?)").bind(to, character, emoji, text, gone, seconds());
  if (talk === "react") {
    if (!EMOJI.includes(emoji)) return answer(400, { error: "Choose one of the reactions shown." });
    // A new row each time, so the program also hears when one is taken back.
    await env.SHEETS.batch([
      env.SHEETS.prepare("DELETE FROM talk WHERE target = ? AND who = ? AND emoji = ?").bind(to, character, emoji),
      add(emoji, "", on === false ? 1 : 0),
    ]);
  } else {
    const words = typeof text === "string" ? text.trim() : "";
    if (!words) return answer(400, { error: "Write something first." });
    if (words.length > MAX_REPLY) return answer(400, { error: `That’s too long. Keep it under ${MAX_REPLY} characters.` });
    const { count } = await env.SHEETS.prepare("SELECT count(*) AS count FROM talk WHERE target = ? AND text != ''").bind(to).first();
    if (count >= MAX_REPLIES) return answer(400, { error: "That’s a long chat already. Take it to the next turn." });
    await env.SHEETS.batch([env.SHEETS.prepare("DELETE FROM talk WHERE at < ?").bind(seconds() - TALK_KEPT), add("", words, 0)]);
  }
  return answer(200, { talk: await shownTalk(env) });
}

/** The program copies this talk into Discord. It asks for what came after the last one it handled. */
export async function talkFor(request, env) {
  if (!env.SHEETS) return answer(503, { error: "No database." });
  if (!(await isProgram(request, env))) return answer(401, { error: "Wrong key." });
  await prepare(env);
  const after = Number(new URL(request.url).searchParams.get("after")) || 0;
  const { results } = await env.SHEETS.prepare("SELECT n, target AS \"to\", who, emoji, text, gone FROM talk WHERE n > ? ORDER BY n LIMIT 200").bind(after).all();
  return answer(200, { talk: results.map(t => ({ ...t, gone: Boolean(t.gone) })) });
}

/** What's on the party table now. The program compares it with what it has already put in Discord. */
export async function chatFor(request, env) {
  if (!env.SHEETS) return answer(503, { error: "No database." });
  if (!(await isProgram(request, env))) return answer(401, { error: "Wrong key." });
  await prepare(env);
  const [chat, notes] = await Promise.all([recentChat(env), sharedNotes(env)]);
  return answer(200, { chat, notes: notes.slice(0, 100).reverse() }); // a list under 100 is complete
}

async function subscribe({ alerts, endpoint, character }, env) {
  if (typeof endpoint !== "string" || endpoint.length > 1000 || !PUSH.test(endpoint)) return answer(400, { error: "This browser’s alerts aren’t supported." });
  if (alerts === "off") {
    await env.SHEETS.prepare("DELETE FROM alerts WHERE endpoint = ?").bind(endpoint).run();
    return answer(200, { ok: true });
  }
  if (!world.characters.some(c => c.id === character)) return answer(400, { error: "Choose who you are first." });
  await env.SHEETS.batch([
    env.SHEETS.prepare("INSERT INTO alerts (endpoint, who, at) VALUES (?, ?, ?) ON CONFLICT (endpoint) DO UPDATE SET who = excluded.who, at = excluded.at").bind(endpoint, character, seconds()),
    env.SHEETS.prepare("DELETE FROM alerts WHERE who = ? AND endpoint NOT IN (SELECT endpoint FROM alerts WHERE who = ? ORDER BY at DESC, rowid DESC LIMIT ?)").bind(character, character, MAX_ALERTS),
  ]);
  return answer(200, { ok: true });
}

const base64url = data => btoa(String.fromCharCode(...new Uint8Array(data))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const CURVE = { name: "ECDSA", namedCurve: "P-256" };

/** The site makes its own signing key for alerts, once. */
async function alertKeys(env) {
  let kept = await recall(env, "alert key");
  if (!kept) {
    const pair = await crypto.subtle.generateKey(CURVE, true, ["sign", "verify"]);
    const made = { public: base64url(await crypto.subtle.exportKey("raw", pair.publicKey)), private: await crypto.subtle.exportKey("jwk", pair.privateKey) };
    await env.SHEETS.prepare("INSERT OR IGNORE INTO kept (id, value, at) VALUES ('alert key', ?, ?)").bind(JSON.stringify(made), seconds()).run();
    kept = await recall(env, "alert key"); // someone else may have been first
  }
  return JSON.parse(kept.value);
}

/** Wakes the phones. An alert carries no text at all: public/sw.js holds the words it shows. */
async function alert(env, who, origin) {
  const { results } = await env.SHEETS.prepare("SELECT endpoint, who FROM alerts").all();
  const due = results.filter(r => who.includes(r.who));
  if (!due.length) return;
  const keys = await alertKeys(env);
  const signer = await crypto.subtle.importKey("jwk", keys.private, CURVE, false, ["sign"]);
  const encode = value => base64url(new TextEncoder().encode(JSON.stringify(value)));
  const passes = new Map();
  const pass = async service => {
    const claims = `${encode({ typ: "JWT", alg: "ES256" })}.${encode({ aud: service, exp: seconds() + 12 * 3600, sub: origin })}`;
    return `${claims}.${base64url(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, signer, new TextEncoder().encode(claims)))}`;
  };
  await Promise.all(due.map(async ({ endpoint }) => {
    const service = new URL(endpoint).origin;
    if (!passes.has(service)) passes.set(service, pass(service));
    const sent = await fetch(endpoint, { method: "POST", headers: { Authorization: `vapid t=${await passes.get(service)}, k=${keys.public}`, TTL: "43200", Topic: "news", Urgency: "high" } }).catch(() => null);
    if (sent && (sent.status === 404 || sent.status === 410)) await env.SHEETS.prepare("DELETE FROM alerts WHERE endpoint = ?").bind(endpoint).run();
    else if (!sent?.ok) console.error("An alert failed", sent ? sent.status : "no answer");
  }));
}
