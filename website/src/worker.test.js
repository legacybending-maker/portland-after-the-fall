// Run: node --experimental-default-type=module --test website/src/worker.test.js
import test from "node:test";
import assert from "node:assert/strict";
import worker, { toMessage } from "./worker.js";

const HOOK = "https://discord.com/api/webhooks/123/abc-DEF_9";
const PASSWORD = "rose city raccoons";

function setup(over = {}) {
  const posts = [];
  globalThis.fetch = async (url, options) => {
    posts.push({ url, body: JSON.parse(options.body) });
    return new Response("{}", { status: over.discord || 200 });
  };
  const env = {
    FAMILY_PASSWORD: PASSWORD, DISCORD_WEBHOOK: HOOK,
    LIMIT: { limit: async () => ({ success: !over.limited }) },
    ASSETS: { fetch: async () => new Response("page") }, ...over.env,
  };
  const send = body => worker.fetch(new Request("https://site.example/api/act", { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body) }), env);
  return { posts, env, send };
}
const good = { character: "erika", kind: "do", text: "I follow the fox.", password: PASSWORD };

test("an action reaches Discord under the character's name", async () => {
  const { posts, send } = setup();
  assert.equal((await send(good)).status, 200);
  assert.equal(posts[0].url, HOOK + "?wait=true");
  assert.equal(posts[0].body.username, "Erika");
  assert.equal(posts[0].body.content, "I follow the fox.");
  assert.deepEqual(posts[0].body.allowed_mentions, { parse: [] });
});

test("bad posts never reach Discord", async () => {
  for (const [change, status] of [[{ password: "guess" }, 401], [{ password: "" }, 401], [{ character: "nobody" }, 400],
    [{ text: "  " }, 400], [{ text: "??" }, 400], [{ text: "x".repeat(1501) }, 400]]) {
    const { posts, send } = setup();
    assert.equal((await send({ ...good, ...change })).status, status, JSON.stringify(change).slice(0, 40));
    assert.equal(posts.length, 0);
  }
  for (const junk of ["{", "null", "7"]) assert.equal((await setup().send(junk)).status, 400);
  assert.equal((await setup({ limited: true }).send(good)).status, 429);
});

test("the box stays closed until both secrets are set properly", async () => {
  for (const env of [{ FAMILY_PASSWORD: "" }, { FAMILY_PASSWORD: "short" }, { DISCORD_WEBHOOK: "" }, { DISCORD_WEBHOOK: "https://evil.example/api/webhooks/1/a" }]) {
    const s = setup({ env });
    assert.equal((await s.send(good)).status, 503);
    const state = await worker.fetch(new Request("https://site.example/api/act"), s.env);
    assert.deepEqual(await state.json(), { ready: false });
  }
});

test("a Discord failure is reported", async () => {
  assert.equal((await setup({ discord: 404 }).send(good)).status, 502);
});

test("messages can't be mistaken for commands or table talk", () => {
  assert.equal(toMessage("do", "!go"), "– !go");
  assert.equal(toMessage("do", "(quietly) I hide"), "– (quietly) I hide");
  assert.equal(toMessage("ask", "?? is it raining"), "? is it raining");
});

test("everything else is the website", async () => {
  const { env } = setup();
  assert.equal(await (await worker.fetch(new Request("https://site.example/"), env)).text(), "page");
});
