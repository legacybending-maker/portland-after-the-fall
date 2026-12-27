// Run: npm test (inside the website folder)
import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import worker from "./worker.js";
import { newsFor } from "./table.js";

const PASSWORD = "rose city raccoons";
const KEY = "k".repeat(32);
const PHONE = "https://fcm.googleapis.com/fcm/send/abc";

function setup(over = {}) {
  const db = new DatabaseSync(":memory:");
  const d1 = (sql, args = []) => ({
    bind: (...values) => d1(sql, values),
    run: async () => { db.prepare(sql).run(...args); },
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    first: async () => db.prepare(sql).get(...args) ?? null,
  });
  const alerts = [], later = [];
  globalThis.fetch = async (url, options) => { alerts.push({ url, ...options }); return new Response(null, { status: over.push || 201 }); };
  const env = {
    FAMILY_PASSWORD: PASSWORD, SHEETS_KEY: KEY, READS: { limit: async () => ({ success: true }) },
    SHEETS: { prepare: sql => d1(sql), batch: async all => { for (const s of all) await s.run(); } }, ...over.env,
  };
  const ask = async (method, body, headers = {}, path = "table") => {
    const r = await worker.fetch(new Request("https://site.example/api/" + path, { method, headers, body: typeof body === "string" ? body : JSON.stringify(body) }), env, { waitUntil: p => later.push(p) });
    await Promise.all(later);
    return { status: r.status, ...(await r.json()) };
  };
  return { db, alerts, talk: (after = 0, key = KEY) => ask("GET", undefined, { Authorization: `Bearer ${key}` }, `talk?after=${after}`), put: (table, key = KEY) => ask("PUT", table, { Authorization: `Bearer ${key}` }), read: body => ask("POST", { password: PASSWORD, ...body }) };
}
const table = (scene, more = {}) => ({ started: true, rounds: [{ number: 1, scene, turns: [], answers: [] }], to_roll: {}, ...more });

test("the program writes the table and only the family reads it", async () => {
  const { put, read } = setup();
  assert.equal((await read()).table, null);
  assert.equal((await put(table("Fog."), "wrong")).status, 401);
  assert.equal((await put(table("Fog."))).status, 200);
  const seen = await read();
  assert.equal(seen.table.rounds[0].scene, "Fog.");
  assert.ok(seen.now - seen.heard < 5);
  const refused = await read({ password: "guess" });
  assert.equal(refused.status, 401);
  assert.ok(!JSON.stringify(refused).includes("Fog"));
  assert.ok(!JSON.stringify(seen).includes('"private"'));
});

test("bad tables and closed doors", async () => {
  const { put } = setup();
  for (const junk of ["{", "null", "{}"]) assert.equal((await put(junk)).status, 400);
  assert.equal((await put("x".repeat(400_001))).status, 413);
  assert.equal((await setup({ env: { SHEETS_KEY: "" } }).put(table("a"), "")).status, 401);
  assert.equal((await setup({ env: { FAMILY_PASSWORD: "" } }).read()).status, 503);
  assert.equal((await setup({ env: { READS: { limit: async () => ({ success: false }) } } }).read()).status, 429);
});

test("players react and reply, and only the program hears it all", async () => {
  const s = setup();
  await s.put(table("Fog.", { rounds: [{ number: 1, scene: "Fog.", turns: [{ who: "jeff", text: "I climb.", id: "111" }], answers: [{ asked: [{ who: "erika", text: "Why?", id: "222" }], answer: "" }] }] }));
  const react = more => s.read({ talk: "react", to: "111", character: "erika", emoji: "😂", ...more });
  const reply = more => s.read({ talk: "reply", to: "222", character: "jeff", text: " Because! ", ...more });
  assert.deepEqual((await react()).talk, [{ to: "111", who: "erika", emoji: "😂", text: "" }]);
  assert.equal((await react()).talk.length, 1);
  assert.equal((await reply()).talk[1].text, "Because!");
  assert.equal((await s.read()).talk.length, 2);
  for (const bad of [react({ to: "999" }), react({ to: undefined }), react({ emoji: "x" }), react({ character: "nobody" }), reply({ text: " " }), reply({ text: "x".repeat(301) })]) assert.equal((await bad).status, 400);
  assert.equal((await reply({ password: "guess" })).status, 401);

  const first = (await s.talk()).talk;
  assert.deepEqual(first.map(t => [t.to, t.who, t.emoji || t.text, t.gone]), [["111", "erika", "😂", false], ["222", "jeff", "Because!", false]]);
  assert.equal((await react({ on: false })).talk.length, 1);
  assert.deepEqual((await s.talk(first[1].n)).talk.map(t => [t.emoji, t.gone]), [["😂", true]]);
  assert.equal((await s.talk(0, "wrong")).status, 401);
});

test("alerts go to the right people", () => {
  const a = table("One.");
  assert.equal(newsFor(a, table("Two.")).length, 5);
  assert.deepEqual(newsFor(a, a), []);
  assert.deepEqual(newsFor(a, table("One.", { to_roll: { jeff: "" } })), ["jeff"]);
  const asked = answer => ({ ...a, rounds: [{ ...a.rounds[0], answers: [{ asked: [{ who: "quinlan", text: "Why?" }], answer }] }] });
  assert.deepEqual(newsFor(a, asked("")), []);
  assert.deepEqual(newsFor(asked(""), asked("Because.")), ["quinlan"]);
});

test("an alert is signed, holds no story, and stops when the device is gone", async () => {
  const s = setup();
  await s.put(table("One."));
  const { alertKey } = await s.read();
  assert.equal((await s.read({ alerts: "on", endpoint: "https://evil.example/x", character: "quinlan" })).status, 400);
  assert.equal((await s.read({ alerts: "on", endpoint: PHONE, character: "quinlan" })).status, 200);
  await s.put(table("Two."));
  assert.equal(s.alerts.length, 1);
  const [sent] = s.alerts;
  assert.equal(sent.url, PHONE);
  assert.equal(sent.body, undefined);
  const [, token, key] = sent.headers.Authorization.match(/^vapid t=(.+), k=(.+)$/);
  assert.equal(key, alertKey);
  const [head, claims, signature] = token.split(".");
  const raw = await crypto.subtle.importKey("raw", Buffer.from(key, "base64url"), { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
  assert.ok(await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, raw, Buffer.from(signature, "base64url"), Buffer.from(`${head}.${claims}`)));
  assert.equal(JSON.parse(Buffer.from(claims, "base64url")).aud, "https://fcm.googleapis.com");

  const gone = setup({ push: 410 });
  await gone.put(table("One."));
  await gone.read({ alerts: "on", endpoint: PHONE, character: "jeff" });
  await gone.put(table("Two."));
  assert.equal(gone.db.prepare("SELECT count(*) AS n FROM alerts").get().n, 0);
});
