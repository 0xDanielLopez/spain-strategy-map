import { test } from "node:test";
import assert from "node:assert/strict";

globalThis.caches = { default: { async match() { return undefined; }, async put() {} } };
let answer = () => new Response("boom", { status: 503 });
globalThis.fetch = async () => answer();
const { default: worker } = await import("../src/index.js");
const env = { ALLOWED_ORIGINS: "https://ok.example" };
const get = () => worker.fetch(new Request("https://x.test/traffic", { headers: { Origin: "https://ok.example" } }), env, { waitUntil() {} });

test("/traffic with the source down and no copy: 502 with a message and CORS, never cached", async () => {
  const res = await get();
  assert.equal(res.status, 502);
  assert.equal(res.headers.get("Cache-Control"), "no-store");
  assert.equal(res.headers.get("Access-Control-Allow-Origin"), "https://ok.example");
  const b = await res.json();
  assert.equal(b.error, "upstream unavailable");
  assert.match(b.detail, /503/);
});

test("/traffic with garbage from the source and no copy: 502", async () => {
  answer = () => new Response("<html>gateway</html>", { status: 200 });
  const res = await get();
  assert.equal(res.status, 502);
  assert.match((await res.json()).detail, /not a DATEX II payload/);
});
