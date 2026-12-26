// Run: npm test (inside the website folder)
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import worker from "./worker.js";

const PASSWORD = "rose city raccoons";
const KEY = "k".repeat(32);

function setup(over = {}) {
  const db = new DatabaseSync(":memory:");
  const d1 = (sql, args = []) => ({
    bind: (...values) => d1(sql, values),
    run: async () => { db.prepare(sql).run(...args); },
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    first: async () => db.prepare(sql).get(...args) ?? null,
  });
  const env = {
    FAMILY_PASSWORD: PASSWORD, SHEETS_KEY: KEY, LIMIT: { limit: async () => ({ success: true }) },
    SHEETS: { prepare: sql => d1(sql) }, ...over,
  };
  const post = async body => {
    const r = await worker.fetch(new Request("https://site.example/api/sheet", { method: "POST", body: JSON.stringify({ password: PASSWORD, ...body }) }), env);
    return { status: r.status, ...(await r.json()) };
  };
  const list = async key => {
    const r = await worker.fetch(new Request("https://site.example/api/sheets", { headers: key === undefined ? {} : { Authorization: `Bearer ${key}` } }), env);
    return { status: r.status, text: await r.text() };
  };
  return { db, post, list };
}
const erika = { character: "erika", word: "foxglove", action: "save", words: { from: "The coast", junk: "no" }, secret: "She fears the bell" };

test("the first save locks the page, and only that word opens it", async () => {
  const { post } = setup();
  assert.equal((await post({ ...erika, action: "open" })).claimed, false);
  assert.equal((await post(erika)).status, 200);
  assert.equal((await post({ ...erika, word: "nightshade" })).status, 403);
  assert.equal((await post({ ...erika, action: "open", word: "nightshade" })).status, 403);
  const mine = await post({ ...erika, action: "open" });
  assert.equal(mine.claimed, true);
  assert.equal(mine.words.from, "The coast");
  assert.equal(mine.words.junk, undefined);
  assert.equal(mine.secret, "She fears the bell");
  assert.equal((await post({ ...erika, character: "jeff", word: "different" })).status, 200);
});

test("the private note goes only to the program", async () => {
  const { db, post, list } = setup();
  await post(erika);
  const open = await list();
  assert.equal(open.status, 200);
  assert.ok(open.text.includes("The coast") && !open.text.includes("bell") && !open.text.includes("secret"));
  assert.ok((await list(KEY)).text.includes("She fears the bell"));
  for (const wrong of ["", "guess"]) assert.equal((await list(wrong)).status, 401);
  assert.equal((await setup({ SHEETS_KEY: "" }).list("")).status, 401);
  const stored = JSON.stringify(db.prepare("SELECT * FROM sheets").all());
  assert.ok(stored.includes("coast") && !stored.includes("foxglove") && !stored.includes("bell"));
});

test("a reset page takes a new word and never shows the old note", async () => {
  const { db, post, list } = setup();
  await post(erika);
  db.exec("UPDATE sheets SET hash = NULL WHERE id = 'erika'");
  const again = await post({ ...erika, action: "open", word: "marigold" });
  assert.deepEqual([again.claimed, again.secret, again.words.from], [false, "", "The coast"]);
  await post({ ...erika, word: "marigold", secret: "" });
  assert.ok(!(await list(KEY)).text.includes("bell"));
});

test("two people can’t claim one page", async () => {
  const { post } = setup();
  const both = await Promise.all([post(erika), post({ ...erika, word: "nightshade" })]);
  assert.deepEqual(both.map(r => r.status).sort(), [200, 403]);
});

test("bad requests change nothing", async () => {
  const { post, list } = setup();
  assert.equal((await post({ ...erika, password: "guess" })).status, 401);
  assert.equal((await post({ ...erika, character: "__proto__" })).status, 400);
  assert.equal((await post({ ...erika, word: "abc" })).status, 400);
  assert.deepEqual(JSON.parse((await list()).text).sheets, {});
  assert.equal((await setup({ SHEETS: undefined }).post(erika)).status, 503);
  assert.equal((await setup({ LIMIT: { limit: async () => ({ success: false }) } }).post(erika)).status, 429);
  const long = setup();
  assert.equal((await long.post({ ...erika, words: { from: "x".repeat(5000) } })).words.from.length, 1200);
});
