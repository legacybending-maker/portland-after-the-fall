// Run: npm test (inside the website folder)
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import worker from "./worker.js";

const PASSWORD = "rose city raccoons";

function setup(over = {}) {
  const db = new DatabaseSync(":memory:");
  const d1 = (sql, args = []) => ({
    bind: (...values) => d1(sql, values),
    run: async () => { db.prepare(sql).run(...args); },
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    first: async () => db.prepare(sql).get(...args) ?? null,
  });
  const allow = { limit: async () => ({ success: true }) };
  const env = {
    FAMILY_PASSWORD: PASSWORD, SHEETS_KEY: "k".repeat(32), LIMIT: allow, READS: allow,
    SHEETS: { prepare: sql => d1(sql), batch: async all => { for (const x of all) await x.run(); } }, ...over,
  };
  const post = path => async body => {
    const r = await worker.fetch(new Request("https://site.example" + path, { method: "POST", body: JSON.stringify({ password: PASSWORD, ...body }) }), env);
    return { status: r.status, ...(await r.json()) };
  };
  return { db, env, notes: post("/api/notes"), sheet: post("/api/sheet"), table: post("/api/table"),
    carried: async (key = env.SHEETS_KEY) => (await worker.fetch(new Request("https://site.example/api/chat", { headers: { Authorization: `Bearer ${key}` } }), env)).json() };
}
const erika = { character: "erika", word: "foxglove" };
const save = { ...erika, action: "save" };

const claim = { ...erika, action: "claim" };
const jeff = { character: "jeff", word: "lanterns" };

test("a note is private until it goes on the party table", async () => {
  const { db, notes, table } = setup();
  assert.deepEqual(await notes(erika), { status: 200, claimed: false });
  assert.deepEqual(await notes({ ...save, text: "Too soon." }), { status: 200, claimed: false });
  assert.deepEqual(await notes(claim), { status: 200, claimed: true, notes: [], received: [] });
  const [note] = (await notes({ ...save, text: " The bell hums at dusk. " })).notes;
  assert.equal(note.text, "The bell hums at dusk.");
  assert.deepEqual(note.to, []);
  assert.deepEqual((await table({})).notes, []);
  assert.ok(!JSON.stringify(db.prepare("SELECT * FROM notes").all()).includes("hums"));

  await notes({ ...save, id: note.id, text: "The bell hums.", to: "party" });
  const [seen] = (await table({})).notes;
  assert.deepEqual([seen.who, seen.text], ["erika", "The bell hums."]);

  const again = (await notes({ ...save, id: note.id, text: "Mine again." })).notes;
  assert.deepEqual(again.map(n => [n.text, n.to]), [["Mine again.", []]]);
  assert.deepEqual((await table({})).notes, []);
});

test("a note sent to chosen players reaches only them", async () => {
  const { db, notes, table } = setup();
  await notes(claim);
  await notes({ ...jeff, action: "claim" });
  await notes({ character: "william", word: "mandolin", action: "claim" });
  const [note] = (await notes({ ...save, text: "Watch the clerk.", to: ["jeff", "erika", "nobody"] })).notes;
  assert.deepEqual(note.to, ["jeff"]);
  assert.deepEqual((await notes(jeff)).received.map(n => [n.who, n.text]), [["erika", "Watch the clerk."]]);
  assert.deepEqual((await notes({ character: "william", word: "mandolin" })).received, []);
  assert.equal((await notes({ ...jeff, word: "mandolin" })).status, 403);
  const open = await table({});
  assert.deepEqual([open.notes, Object.keys(open.mail)], [[], ["jeff"]]);
  assert.ok(!JSON.stringify([open, db.prepare("SELECT * FROM notes").all()]).includes("clerk"));

  // A change is news again, and taking someone off the list takes the note back.
  await notes({ ...save, id: note.id, text: "Trust the clerk.", to: ["jeff"] });
  assert.ok((await table({})).mail.jeff > open.mail.jeff);
  await notes({ ...save, id: note.id, text: "Trust the clerk.", to: ["william"] });
  assert.deepEqual((await notes(jeff)).received, []);
  await notes({ ...jeff, action: "delete", id: note.id });
  assert.equal((await notes({ character: "william", word: "mandolin" })).received.length, 1);
  await notes({ ...erika, action: "delete", id: note.id });
  assert.deepEqual((await table({})).mail, {});
});

test("only that player's word opens, changes or deletes notes", async () => {
  const { notes } = setup();
  await notes(claim);
  await notes({ ...jeff, action: "claim" });
  const [note] = (await notes({ ...save, text: "Secret." })).notes;
  for (const action of ["list", "claim", "save", "delete"]) assert.equal((await notes({ ...save, action, id: note.id, text: "x", word: "nightshade" })).status, 403);
  assert.equal((await notes({ ...jeff, action: "save", id: note.id, text: "Taken.", to: "party" })).status, 404);
  await notes({ ...jeff, action: "delete", id: note.id });
  assert.deepEqual((await notes(erika)).notes.map(n => n.text), ["Secret."]);
  assert.deepEqual((await notes({ ...erika, action: "delete", id: note.id })).notes, []);
  assert.equal((await notes({ ...erika, password: "guess" })).status, 401);
});

test("notes and the character page share one word", async () => {
  const { db, notes, sheet } = setup();
  await notes(claim);
  await notes({ ...save, text: "First." });
  assert.equal((await sheet({ ...erika, word: "nightshade", action: "open" })).status, 403);
  await sheet({ ...save, words: { from: "The coast" }, secret: "She fears the bell" });
  // After a reset the notes and public words stay, and the old private note to the dungeon master never shows.
  db.prepare("UPDATE sheets SET hash = NULL WHERE id = 'erika'").run();
  const fresh = { ...erika, word: "marigold" };
  assert.equal((await notes(fresh)).notes, undefined);
  assert.deepEqual((await notes({ ...fresh, action: "claim" })).notes.map(n => n.text), ["First."]);
  const page = await sheet({ ...fresh, action: "open" });
  assert.deepEqual([page.words.from, page.secret], ["The coast", ""]);
});

test("bad notes are refused, and a changed key never breaks the list", async () => {
  const { env, notes } = setup();
  await notes(claim);
  await notes({ ...jeff, action: "claim" });
  for (const text of ["", "  ", 7, "x".repeat(2001)]) assert.equal((await notes({ ...save, text })).status, 400);
  await notes({ ...save, text: "Old.", to: ["jeff"] });
  env.SHEETS_KEY = "n".repeat(32);
  assert.deepEqual((await notes(erika)).notes.map(n => [n.text, n.lost]), [["", true]]);
  assert.deepEqual((await notes(jeff)).received, []);
  assert.equal((await setup({ SHEETS_KEY: "" }).notes(erika)).status, 503);
});

test("chat on the party table", async () => {
  const { table } = setup();
  await table({ chat: "say", character: "erika", text: " Who has the rope? " });
  const { chat } = await table({ chat: "say", character: "jeff", text: "I do." });
  assert.deepEqual(chat.map(c => [c.who, c.text]), [["erika", "Who has the rope?"], ["jeff", "I do."]]);
  assert.equal((await table({ chat: "remove", character: "jeff", id: chat[0].id })).chat.length, 2);
  assert.equal((await table({ chat: "remove", character: "erika", id: chat[0].id })).chat.length, 1);
  assert.equal((await table({})).chat.length, 1);
  for (const bad of [{ character: "nobody", text: "Hi" }, { character: "jeff", text: " " }, { character: "jeff", text: "x".repeat(1001) }]) assert.equal((await table({ chat: "say", ...bad })).status, 400);
  assert.equal((await table({ chat: "say", character: "jeff", text: "Hi", password: "guess" })).status, 401);
});

test("the program gets what's on the party table, and never a private note", async () => {
  const { notes, table, carried } = setup();
  await notes(claim);
  await notes({ ...save, text: "Private." });
  await notes({ ...save, text: "For Jeff.", to: ["jeff"] });
  assert.deepEqual(await carried(), { chat: [], notes: [] });
  const [note] = (await notes({ ...save, text: "For all.", to: "party" })).notes;
  await notes({ ...save, text: "Second.", to: "party" });
  await table({ chat: "say", character: "jeff", text: "Thanks." });
  const now = await carried();
  assert.deepEqual(now.notes.map(n => [n.who, n.text]), [["erika", "For all."], ["erika", "Second."]]);
  assert.deepEqual(now.chat.map(c => [c.who, c.text]), [["jeff", "Thanks."]]);
  assert.deepEqual(Object.keys(now.notes[0]).sort(), ["at", "id", "text", "who"]);
  await notes({ ...save, id: note.id, text: "Only mine now." });
  assert.deepEqual((await carried()).notes.map(n => n.text), ["Second."]);
  assert.equal((await carried("guess")).chat, undefined);
});
