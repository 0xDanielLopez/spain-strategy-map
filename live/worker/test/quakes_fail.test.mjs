import { test } from "node:test";
import assert from "node:assert/strict";

globalThis.caches = { default: { async match() { return undefined; }, async put() {} } };
globalThis.fetch = async () => new Response("boom", { status: 503 });
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example" };

test("/quakes with the source down and no copy: 502 with a message and CORS, never cached", async () => {
  const res = await worker.fetch(new Request("https://x.test/quakes", { headers: { Origin: "https://ok.example" } }), env, { waitUntil() {} });
  assert.equal(res.status, 502);
  assert.equal(res.headers.get("Cache-Control"), "no-store");
  assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  const b = await res.json();
  assert.equal(b.error, "upstream unavailable");
  assert.match(b.detail, /503/);
});
