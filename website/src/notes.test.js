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
  return { db, env, notes: post("/api/notes"), sheet: post("/api/sheet"), table: post("/api/table") };
}
const erika = { character: "erika", word: "foxglove" };
const save = { ...erika, action: "save" };

test("a note is private until it is shared", async () => {
  const { db, notes, table } = setup();
  assert.deepEqual(await notes(erika), { status: 200, claimed: false, notes: [] });
  const [note] = (await notes({ ...save, text: " The bell hums at dusk. " })).notes;
  assert.equal(note.text, "The bell hums at dusk.");
  assert.equal(note.shared, false);
  assert.deepEqual((await table({})).notes, []);
  assert.ok(!JSON.stringify(db.prepare("SELECT * FROM notes").all()).includes("hums"));

  await notes({ ...save, id: note.id, text: "The bell hums.", shared: true });
  const [seen] = (await table({})).notes;
  assert.deepEqual([seen.who, seen.text], ["erika", "The bell hums."]);

  const again = (await notes({ ...save, id: note.id, text: "Mine again." })).notes;
  assert.deepEqual(again.map(n => [n.text, n.shared]), [["Mine again.", false]]);
  assert.deepEqual((await table({})).notes, []);
});

test("only that player's word opens, changes or deletes notes", async () => {
  const { notes } = setup();
  const [note] = (await notes({ ...save, text: "Secret." })).notes;
  for (const action of ["list", "save", "delete"]) assert.equal((await notes({ ...save, action, id: note.id, text: "x", word: "nightshade" })).status, 403);
  const jeff = { character: "jeff", word: "lanterns" };
  assert.equal((await notes({ ...jeff, action: "save", id: note.id, text: "Taken.", shared: true })).status, 404);
  await notes({ ...jeff, action: "save", text: "Jeff's own." });
  assert.equal((await notes({ ...jeff, action: "delete", id: note.id })).notes.length, 1);
  assert.deepEqual((await notes(erika)).notes.map(n => n.text), ["Secret."]);
  assert.deepEqual((await notes({ ...erika, action: "delete", id: note.id })).notes, []);
  assert.equal((await notes({ ...erika, password: "guess" })).status, 401);
});

test("notes and the character page share one word", async () => {
  const { db, notes, sheet } = setup();
  await notes({ ...save, text: "First." });
  assert.equal((await sheet({ ...erika, word: "nightshade", action: "open" })).status, 403);
  await sheet({ ...save, words: { from: "The coast" }, secret: "She fears the bell" });
  // After a reset the notes and public words stay, and the old private note to the dungeon master never shows.
  db.prepare("UPDATE sheets SET hash = NULL WHERE id = 'erika'").run();
  const fresh = { ...erika, word: "marigold" };
  assert.deepEqual((await notes(fresh)).notes, []);
  assert.deepEqual((await notes({ ...fresh, action: "save", text: "Second." })).notes.map(n => n.text), ["Second.", "First."]);
  const page = await sheet({ ...fresh, action: "open" });
  assert.deepEqual([page.words.from, page.secret], ["The coast", ""]);
});

test("bad notes are refused, and a changed key never breaks the list", async () => {
  const { env, notes } = setup();
  for (const text of ["", "  ", 7, "x".repeat(2001)]) assert.equal((await notes({ ...save, text })).status, 400);
  await notes({ ...save, text: "Old." });
  env.SHEETS_KEY = "n".repeat(32);
  assert.deepEqual((await notes(erika)).notes.map(n => [n.text, n.lost]), [["", true]]);
  assert.equal((await setup({ SHEETS_KEY: "" }).notes(erika)).status, 503);
});
