import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseAvailability, parseNames, due, step, Watch } from "../src/watch.js";

const html = (n) => readFileSync(new URL(`./fixtures/${n}.html`, import.meta.url), "utf8");
const FREE = html("nic_free");
const TAKEN = html("nic_taken");
const N = "example-free.es";

const row = (name, src, alt) =>
  `<tr><th scope="row" class="name">${name}</th><td class="disp"><img src="/sgnd/images/${src}.gif" alt="${alt}" title="x" /></td></tr>`;
const table = (...rows) => `<table class="dominios"><tr><th scope="col" class="hdr name">D</th></tr>${rows.join("")}</table>`;

test("parseAvailability on fixtures", () => {
  assert.equal(parseAvailability(FREE, "qx7kv93mzp2w.es"), "free");
  assert.equal(parseAvailability(TAKEN, "google.es"), "taken");
  assert.equal(parseAvailability(TAKEN, "  GOOGLE.es "), "taken");
  assert.equal(parseAvailability(TAKEN, "google.com.es"), "taken");
  assert.equal(parseAvailability(TAKEN, "nothere.es"), "unknown");
});

test("parseAvailability fail closed", () => {
  assert.equal(parseAvailability("<html>no table</html>", N), "unknown");
  assert.equal(parseAvailability(table(row(N, "icon_disp_yes", "yes"), row(N, "icon_disp_yes", "yes")), N), "unknown");
  assert.equal(parseAvailability(table(row(N, "icon_disp_yes", "no")), N), "unknown");
  assert.equal(parseAvailability(table(row(N, "icon_disp_no", "yes")), N), "unknown");
  assert.equal(parseAvailability(table(row(N, "icon_other", "maybe")), N), "unknown");
  assert.equal(parseAvailability(table(row("example-free.com.es", "icon_disp_yes", "yes")), N), "unknown");
  assert.equal(parseAvailability(table(row(`<a href="/x">${N}</a>`, "icon_disp_yes", "yes")), N), "free");
  assert.equal(parseAvailability(table(row(N, "icon_disp_no", "no")), N), "taken");
});

test("parseAvailability attribute boundary and row isolation", () => {
  const w = (img) => `<table class="dominios"><tr><th scope="row" class="name">${N}</th><td class="disp">${img}</td></tr></table>`;
  assert.equal(parseAvailability(w('<img src="/i/icon_disp_yes.gif" data-alt="yes" alt="no">'), N), "unknown");
  assert.equal(parseAvailability(w('<img data-src="/i/icon_disp_yes.gif" src="/i/icon_disp_no.gif" alt="yes">'), N), "unknown");
  assert.equal(parseAvailability(w('<img src="/i/icon_disp_yes.gif" alt="yes">'), N), "free");
  // Row without end tag must not borrow the next row's icon.
  const open = `<table class="dominios"><tr><th scope="row" class="name">${N}</th><td class="status">x</td><tr><th scope="row" class="name">example-free.com.es</th><td class="disp"><img src="/i/icon_disp_yes.gif" alt="yes"></td></tr></table>`;
  assert.equal(parseAvailability(open, N), "unknown");
  // .es free while .com.es taken, in both orders.
  const a = row("example-free.com.es", "icon_disp_no", "no");
  const b = row(N, "icon_disp_yes", "yes");
  assert.equal(parseAvailability(table(a, b), N), "free");
  assert.equal(parseAvailability(table(b, a), N), "free");
  assert.equal(parseAvailability(table(b, a), "example-free.com.es"), "taken");
  // Two disp cells in one row.
  const two = `<table class="dominios"><tr><th scope="row" class="name">${N}</th><td class="disp"><img src="/i/icon_disp_yes.gif" alt="yes"></td><td class="disp"><img src="/i/icon_disp_no.gif" alt="no"></td></tr></table>`;
  assert.equal(parseAvailability(two, N), "unknown");
});

test("parseNames", () => {
  const r = parseNames("Example-A.es, foo.com.es bad_.es\nexample-a.es,example-b.es");
  assert.deepEqual(r.names, ["example-a.es", "example-b.es"]);
  assert.equal(r.invalid, 2);
  assert.deepEqual(parseNames("").names, []);
});

test("due", () => {
  const cfg = { fastFrom: "2026-12-01T10:00:00.000Z", fastTo: "2026-12-01T11:00:00.000Z" };
  assert.equal(due(new Date("2026-12-01T10:03:00Z"), cfg), true);
  assert.equal(due(new Date("2026-12-01T11:03:00Z"), cfg), false);
  assert.equal(due(new Date("2026-12-01T09:59:00Z"), cfg), false);
  assert.equal(due(new Date("2026-12-01T09:50:00Z"), cfg), true);
  assert.equal(due(new Date("2026-12-01T10:03:00Z"), {}), false);
  assert.equal(due(new Date("2026-12-01T10:03:00Z"), { fastFrom: cfg.fastFrom }), false);
});

const T0 = new Date("2026-12-01T08:00:00Z");
const mins = (m) => new Date(T0.getTime() + m * 60000);
const kinds = (r) => r.messages.map((m) => m.kind);
const free = { result: "free" };
const taken = { result: "taken" };

test("step first observation", () => {
  let r = step(null, taken, T0, {}, N);
  assert.deepEqual(kinds(r), ["start"]);
  assert.equal(r.messages[0].critical, false);
  assert.equal(r.next.state, "taken");
  assert.equal(r.next.lastCheck, T0.toISOString());
  r = step({ state: null }, free, T0, {}, N);
  assert.deepEqual(kinds(r), ["free"]);
  assert.equal(r.messages[0].critical, true);
  assert.equal(r.next.state, "free");
});

test("step transitions and repeat", () => {
  let r = step({ state: "taken" }, free, T0, {}, N);
  assert.deepEqual(kinds(r), ["free"]);
  assert.match(r.messages[0].text, /example-free\.es está LIBRE/);
  assert.equal(r.next.lastFreeAlert, T0.toISOString());
  const s = r.next;
  assert.deepEqual(kinds(step(s, free, mins(59), {}, N)), []);
  r = step(s, free, mins(60), {}, N);
  assert.deepEqual(kinds(r), ["free"]);
  assert.equal(r.next.lastFreeAlert, mins(60).toISOString());
  r = step(s, taken, mins(5), {}, N);
  assert.deepEqual(kinds(r), ["taken_again"]);
  assert.equal(r.messages[0].critical, true);
  assert.equal(r.next.state, "taken");
  assert.deepEqual(kinds(step({ state: "taken" }, taken, T0, {}, N)), []);
});

test("step errors and recovery", () => {
  let st = { state: "taken", errors: 0 };
  const unk = { result: "unknown", reason: "http 503" };
  for (let i = 1; i <= 4; i++) st = step(st, unk, mins(i), {}, N).next;
  let r = step(st, unk, mins(5), {}, N);
  assert.equal(st.errors, 4);
  assert.deepEqual(kinds(r), []);
  assert.equal(r.next.errors, 5);
  r = step(r.next, unk, mins(6), {}, N);
  assert.deepEqual(kinds(r), ["error"]);
  assert.equal(r.messages[0].critical, true);
  assert.match(r.messages[0].text, /6 comprobaciones \(http 503\)/);
  assert.equal(r.next.errorAlerted, true);
  assert.equal(r.next.state, "taken");
  r = step(r.next, unk, mins(7), {}, N);
  assert.deepEqual(kinds(r), []);
  r = step(r.next, taken, mins(8), {}, N);
  assert.deepEqual(kinds(r), ["recovered"]);
  assert.equal(r.messages[0].critical, false);
  assert.equal(r.next.errorAlerted, false);
  assert.equal(r.next.errors, 0);
  assert.equal(r.next.lastOk, mins(8).toISOString());
});

test("step fast window messages once", () => {
  const cfg = { fastFrom: mins(10).toISOString(), fastTo: mins(60).toISOString() };
  let r = step({ state: "taken", since: mins(-60).toISOString() }, taken, mins(5), cfg, N);
  assert.deepEqual(kinds(r), []);
  r = step(r.next, taken, mins(10), cfg, N);
  assert.deepEqual(kinds(r), ["window_start"]);
  assert.equal(r.next.fastNotified, cfg.fastFrom);
  assert.match(r.messages[0].text, /01-12 09:00 UTC/);
  assert.deepEqual(kinds(step(r.next, taken, mins(11), cfg, N)), []);
  r = step(r.next, taken, mins(61), cfg, N);
  assert.deepEqual(kinds(r), ["window_end"]);
  assert.equal(r.next.windowEndNotified, cfg.fastTo);
  assert.deepEqual(kinds(step(r.next, taken, mins(62), cfg, N)), []);
  const cfg2 = { fastFrom: mins(100).toISOString(), fastTo: mins(160).toISOString() };
  assert.deepEqual(kinds(step(r.next, taken, mins(100), cfg2, N)), ["window_start"]);
  for (const m of [...step({ state: "taken" }, taken, mins(10), cfg, N).messages]) assert.doesNotMatch(m.text, /[–—]/);
});

test("step window_end only if taken through the whole window", () => {
  const cfg = { fastFrom: mins(10).toISOString(), fastTo: mins(60).toISOString() };
  // Taken, free, then registered again by the user inside the window: no window_end.
  let r = step({ state: "taken", since: mins(-60).toISOString() }, taken, mins(10), cfg, N);
  assert.deepEqual(kinds(r), ["window_start"]);
  r = step(r.next, free, mins(30), cfg, N);
  r = step(r.next, taken, mins(35), cfg, N);
  assert.deepEqual(kinds(r), ["taken_again"]);
  assert.deepEqual(kinds(step(r.next, taken, mins(61), cfg, N)), []);
  // Name added after the window, never observed inside it: no window_end.
  r = step(null, taken, mins(61), cfg, N);
  assert.deepEqual(kinds(r), ["start"]);
  assert.deepEqual(kinds(step(r.next, taken, mins(62), cfg, N)), []);
});

// Watch.run harness
function makeStorage() {
  const m = new Map();
  return {
    m,
    async get(k) { return m.get(k); },
    async put(k, v) { m.set(k, v); },
    async delete(k) { return m.delete(k); },
    async list({ prefix } = {}) { return new Map([...m].filter(([k]) => !prefix || k.startsWith(prefix))); },
  };
}
function harness(over = {}) {
  const calls = [];
  const state = { nic: FREE, tgOk: true, nicStatus: 200, failChats: new Set() };
  const fetchImpl = async (url, init) => {
    url = String(url);
    calls.push({ url, init });
    if (url.startsWith("https://api.telegram.org/")) {
      const body = JSON.parse(init.body);
      return new Response(JSON.stringify({ ok: state.tgOk && !state.failChats.has(String(body.chat_id)), result: { message_id: 7 }, chat: body.chat_id }), { status: 200 });
    }
    return new Response(state.nic, { status: state.nicStatus });
  };
  const storage = makeStorage();
  const env = { WATCH_DOMAINS: "qx7kv93mzp2w.es", WATCH_TG_TOKEN: "tok", WATCH_TG_CHAT_ID: "111", ...over };
  const w = new Watch({ storage }, env, fetchImpl);
  return { w, calls, state, storage, tg: () => calls.filter((c) => c.url.includes("api.telegram.org")) };
}
const NAME = "qx7kv93mzp2w.es";
const NOW = "2026-12-01T08:00:00.000Z";

test("Watch.run config missing -> no fetch", async () => {
  for (const over of [{ WATCH_DOMAINS: "" }, { WATCH_TG_TOKEN: "" }, { WATCH_TG_CHAT_ID: "" }]) {
    const h = harness(over);
    assert.deepEqual(await h.w.run(NOW), { skipped: "config" });
    assert.equal(h.calls.length, 0);
  }
});

test("Watch.run not due", async () => {
  const h = harness();
  assert.deepEqual(await h.w.run("2026-12-01T08:03:00.000Z"), { skipped: "not_due" });
  assert.equal(h.calls.length, 0);
});

test("Watch.run free alert, 2 chats for critical, request shape", async () => {
  const h = harness({ WATCH_TG_CRITICAL_CHAT_ID: "999" });
  const logs = [];
  const orig = console.log;
  console.log = (...a) => logs.push(a.join(" "));
  let s;
  try { s = await h.w.run(NOW); } finally { console.log = orig; }
  assert.equal(s.free, 1);
  assert.deepEqual(s.sent, [{ kind: "free", ok: true, message_id: 7 }]);
  const nic = h.calls[0];
  assert.match(nic.url, /tDominio\.nombreDominio=qx7kv93mzp2w&flag=activado/);
  assert.equal(nic.init.headers["User-Agent"], "Mozilla/5.0 (compatible; domain-watch/1.0)");
  const chats = h.tg().map((c) => JSON.parse(c.init.body).chat_id);
  assert.deepEqual(chats, ["999", "111"]);
  assert.equal(JSON.parse(h.tg()[0].init.body).disable_web_page_preview, true);
  assert.equal(JSON.stringify(s).includes(NAME), false);
  assert.equal(logs.length, 1);
  assert.equal(logs.join("\n").includes(NAME), false);
  assert.equal(logs.join("\n").includes("qx7kv93mzp2w"), false);
});

test("Watch.run non-critical goes to one chat", async () => {
  const h = harness({ WATCH_TG_CRITICAL_CHAT_ID: "999", WATCH_DOMAINS: "google.es" });
  h.state.nic = TAKEN;
  const s = await h.w.run(NOW);
  assert.deepEqual(s.sent.map((m) => m.kind), ["start"]);
  assert.deepEqual(h.tg().map((c) => JSON.parse(c.init.body).chat_id), ["111"]);
});

test("Watch.run persist-after-send", async () => {
  const h = harness();
  h.state.tgOk = false;
  let s = await h.w.run(NOW);
  assert.equal(s.sent[0].ok, false);
  const [key] = [...h.storage.m.keys()];
  assert.match(key, /^n:[0-9a-f]{16}$/);
  assert.equal(h.storage.m.get(key).state, undefined);
  h.state.tgOk = true;
  s = await h.w.run("2026-12-01T08:10:00.000Z");
  assert.deepEqual(s.sent.map((m) => m.kind), ["free"]);
  assert.equal(s.sent[0].ok, true);
  assert.equal(h.storage.m.get(key).state, "free");
  s = await h.w.run("2026-12-01T08:20:00.000Z");
  assert.deepEqual(s.sent, []);
});

test("Watch.run unknown reasons never leak, http status", async () => {
  const h = harness();
  h.state.nicStatus = 503;
  const s = await h.w.run(NOW);
  assert.equal(s.unknown, 1);
  const [key] = [...h.storage.m.keys()];
  assert.equal(h.storage.m.get(key).errors, 1);
  const h2 = harness();
  h2.w.fetchImpl = async () => { throw new TypeError("boom https://nic.es/x?qx7kv93mzp2w"); };
  const s2 = await h2.w.run(NOW);
  assert.equal(s2.unknown, 1);
  assert.equal(JSON.stringify(s2).includes("boom"), false);
});

test("Watch.run prunes removed names", async () => {
  const h = harness();
  await h.storage.put("n:deadbeefdeadbeef", { state: "taken" });
  await h.storage.put("other", 1);
  await h.w.run(NOW);
  assert.equal(h.storage.m.has("n:deadbeefdeadbeef"), false);
  assert.equal(h.storage.m.has("other"), true);
  assert.equal([...h.storage.m.keys()].filter((k) => k.startsWith("n:")).length, 1);
});

test("Watch.fetch reads time from body", async () => {
  const h = harness();
  const res = await h.w.fetch(new Request("https://watch.internal/run", { method: "POST", body: "2026-12-01T08:03:00.000Z" }));
  assert.deepEqual(await res.json(), { skipped: "not_due" });
});

test("Watch.run broken critical chat does not loop", async () => {
  const h = harness({ WATCH_TG_CRITICAL_CHAT_ID: "999" });
  h.state.failChats.add("999");
  let s = await h.w.run("2026-12-01T08:00:00.000Z");
  assert.deepEqual(s.sent.map((m) => [m.kind, m.ok]), [["free", true]]);
  assert.equal(s.critical_failed, 1);
  await h.w.run("2026-12-01T08:10:00.000Z");
  await h.w.run("2026-12-01T08:20:00.000Z");
  assert.equal(h.tg().filter((c) => JSON.parse(c.init.body).chat_id === "111").length, 1);
  // Both chats down: not delivered, state not advanced.
  const h2 = harness({ WATCH_TG_CRITICAL_CHAT_ID: "999" });
  h2.state.failChats.add("999").add("111");
  s = await h2.w.run(NOW);
  assert.equal(s.sent[0].ok, false);
  assert.equal([...h2.storage.m.values()][0].state, undefined);
});

test("Watch.run failed error alert is retried", async () => {
  const h = harness();
  h.state.nicStatus = 503;
  for (let i = 0; i < 5; i++) await h.w.run(`2026-12-01T08:${i}0:00.000Z`);
  const [key] = [...h.storage.m.keys()];
  assert.equal(h.storage.m.get(key).errors, 5);
  h.state.tgOk = false;
  let s = await h.w.run("2026-12-01T08:50:00.000Z");
  assert.deepEqual(s.sent.map((m) => [m.kind, m.ok]), [["error", false]]);
  assert.equal(h.storage.m.get(key).errorAlerted, undefined);
  h.state.tgOk = true;
  s = await h.w.run("2026-12-01T09:00:00.000Z");
  assert.deepEqual(s.sent.map((m) => [m.kind, m.ok]), [["error", true]]);
  assert.equal(h.storage.m.get(key).errorAlerted, true);
  s = await h.w.run("2026-12-01T09:10:00.000Z");
  assert.deepEqual(s.sent, []);
});

test("Watch.run exception path leaks nothing to logs", async () => {
  const h = harness();
  h.w.fetchImpl = async () => { throw new TypeError("boom https://nic.es/x?qx7kv93mzp2w"); };
  const logs = [];
  const orig = console.log;
  console.log = (...a) => logs.push(a.join(" "));
  let s;
  try { s = await h.w.run(NOW); } finally { console.log = orig; }
  const all = JSON.stringify(s) + logs.join("\n");
  assert.equal(logs.length, 1);
  for (const bad of ["boom", "nic.es", "qx7kv93mzp2w", "http"]) assert.equal(all.includes(bad), false);
});

test("Watch.run is not re-entrant", async () => {
  const h = harness();
  let release;
  const gate = new Promise((r) => (release = r));
  const inner = h.w.fetchImpl;
  h.w.fetchImpl = async (...a) => { await gate; return inner(...a); };
  const first = h.w.run(NOW);
  assert.deepEqual(await h.w.run(NOW), { skipped: "busy" });
  release();
  assert.equal((await first).checked, 1);
  assert.equal((await h.w.run("2026-12-01T08:10:00.000Z")).checked, 1);
});
