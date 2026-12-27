const MIN_PASSWORD = 10;

export const answer = (status, body) => Response.json(body, { status, headers: { "Cache-Control": "no-store" } });

const password = env => (env.FAMILY_PASSWORD || "").trim();
export const familyIsOpen = env => password(env).length >= MIN_PASSWORD;
export const isFamily = (given, env) => same(String(given || "").trim(), password(env));

/** Compares digests, so the time taken says nothing about the password. */
export async function same(a, b) {
  const digest = async s => new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  const [x, y] = await Promise.all([digest(a), digest(b)]);
  return x.reduce((diff, byte, i) => diff | (byte ^ y[i]), 0) === 0;
}

export async function tooFast(request, env) {
  const { success } = await env.LIMIT.limit({ key: request.headers.get("CF-Connecting-IP") || "unknown" });
  return !success;
}

const MIN_KEY = 20;
/** The key the dungeon master program shows, or "" while none is set. */
export const programKey = env => {
  const key = (env.SHEETS_KEY || "").trim();
  return key.length >= MIN_KEY ? key : "";
};
export const isProgram = async (request, env) => programKey(env) !== "" && same(request.headers.get("Authorization") || "", `Bearer ${programKey(env)}`);
