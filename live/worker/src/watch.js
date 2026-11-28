// Private watcher: checks the nic.es public search for secret names and alerts via Telegram.
// Never log or return names, URLs, html or error messages.

const NAME_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.es$/;
const UA = "Mozilla/5.0 (compatible; domain-watch/1.0)";
const REPOST_MS = 60 * 60 * 1000;
const LINK = "https://www.dominios.es/es";

export function parseAvailability(html, domain) {
  try {
    const dom = String(domain || "").trim().toLowerCase();
    const t = /<table\b[^>]*class="dominios"[^>]*>([\s\S]*?)<\/table>/i.exec(String(html || ""));
    if (!t || !dom) return "unknown";
    let match = null;
    let count = 0;
    for (const m of t[1].matchAll(/<tr\b[^>]*>([\s\S]*?)<\/tr>/gi)) {
      // A row missing its end tag swallowed the next one: fail closed.
      if (/<tr\b/i.test(m[1])) return "unknown";
      const th = /<th\b[^>]*scope="row"[^>]*class="name"[^>]*>([\s\S]*?)<\/th>/i.exec(m[1]);
      if (!th) continue;
      const name = th[1].replace(/<[^>]*>/g, "").trim().toLowerCase();
      if (name === dom) {
        count++;
        match = m[1];
      }
    }
    if (count !== 1) return "unknown";
    if ((match.match(/<th\b[^>]*class="name"/gi) || []).length > 1 || (match.match(/<td\b[^>]*class="disp"/gi) || []).length > 1) return "unknown";
    const td = /<td\b[^>]*class="disp"[^>]*>([\s\S]*?)<\/td>/i.exec(match);
    if (!td) return "unknown";
    const img = /<img\b[^>]*>/i.exec(td[1]);
    if (!img) return "unknown";
    const src = /(?:^|\s)src="([^"]*)"/i.exec(img[0]);
    const alt = /(?:^|\s)alt="([^"]*)"/i.exec(img[0]);
    if (!src || !alt) return "unknown";
    const yes = src[1].includes("icon_disp_yes") && alt[1] === "yes";
    const no = src[1].includes("icon_disp_no") && alt[1] === "no";
    if (yes && !no) return "free";
    if (no && !yes) return "taken";
    return "unknown";
  } catch (_) {
    return "unknown";
  }
}

export function parseNames(str) {
  const seen = new Set();
  let invalid = 0;
  for (const raw of String(str || "").split(/[\s,]+/)) {
    const n = raw.trim().toLowerCase();
    if (!n || seen.has(n)) continue;
    seen.add(n);
    if (!NAME_RE.test(n)) invalid++;
  }
  const names = [...seen].filter((n) => NAME_RE.test(n));
  return { names, invalid };
}

function windowOf(cfg) {
  if (!cfg || !cfg.fastFrom || !cfg.fastTo) return null;
  const from = Date.parse(cfg.fastFrom);
  const to = Date.parse(cfg.fastTo);
  if (Number.isNaN(from) || Number.isNaN(to)) return null;
  return { from, to };
}

export function due(now, cfg) {
  const w = windowOf(cfg);
  const t = now.getTime();
  if (w && w.from <= t && t < w.to) return true;
  return now.getUTCMinutes() % 10 === 0;
}

function fmtUtc(iso) {
  const d = new Date(iso);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getUTCDate())}-${p(d.getUTCMonth() + 1)} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())} UTC`;
}

export function step(prev, obs, now, cfg, name = "") {
  const p = prev || {};
  const nowIso = now.toISOString();
  const next = { ...p, lastCheck: nowIso };
  const messages = [];
  const msg = (kind, critical, text) => messages.push({ kind, critical, text });

  if (obs.result === "unknown") {
    next.errors = (p.errors || 0) + 1;
    if (next.errors >= 6 && !p.errorAlerted) {
      msg("error", true, `No puedo leer nic.es para ${name} desde hace ${next.errors} comprobaciones (${obs.reason || "desconocido"}). Compruébalo a mano en ${LINK}`);
      next.errorAlerted = true;
    }
    return { next, messages };
  }

  if (p.errorAlerted) {
    msg("recovered", false, `Vuelvo a leer nic.es para ${name}.`);
    next.errorAlerted = false;
  }
  next.errors = 0;
  next.lastOk = nowIso;

  const first = !prev || !prev.state;
  const freeAlert = () => {
    msg("free", true, `🟢 ${name} está LIBRE en el registro .es. Regístralo ya: ${LINK}`);
    next.lastFreeAlert = nowIso;
  };

  if (obs.result === "free") {
    if (first || p.state === "taken") {
      freeAlert();
      next.state = "free";
      next.since = nowIso;
    } else if (!p.lastFreeAlert || now.getTime() - Date.parse(p.lastFreeAlert) >= REPOST_MS) {
      freeAlert();
    }
  } else {
    if (first) {
      msg("start", false, `Vigilo ${name}: ahora está registrado. Te aviso aquí cuando quede libre.`);
    } else if (p.state === "free") {
      msg("taken_again", true, `${name} vuelve a estar registrado (por ti o por otro). Compruébalo en ${LINK}`);
    }
    if (first || p.state === "free") {
      next.state = "taken";
      next.since = nowIso;
    }
    const w = windowOf(cfg);
    if (w) {
      const t = now.getTime();
      if (w.from <= t && t < w.to && p.fastNotified !== cfg.fastFrom) {
        msg("window_start", true, `Empieza la ventana de liberación de ${name}: compruebo cada minuto hasta ${fmtUtc(cfg.fastTo)}. Ahora sigue registrado.`);
        next.fastNotified = cfg.fastFrom;
      } else if (
        t >= w.to &&
        p.windowEndNotified !== cfg.fastTo &&
        p.fastNotified === cfg.fastFrom &&
        Date.parse(p.since) < w.from
      ) {
        // Only if the name stayed taken through the whole window.
        msg("window_end", true, `Pasó la ventana y ${name} sigue registrado: seguramente lo renovaron. Sigo mirando cada 10 minutos.`);
        next.windowEndNotified = cfg.fastTo;
      }
    }
  }
  return { next, messages };
}

async function keyFor(name) {
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(name));
  const hex = [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
  return "n:" + hex.slice(0, 16);
}

export class Watch {
  constructor(ctx, env, fetchImpl) {
    this.ctx = ctx;
    this.env = env || {};
    this.fetchImpl = fetchImpl || ((...a) => fetch(...a));
  }

  async fetch(request) {
    const nowIso = (await request.text()).trim();
    return Response.json(await this.run(nowIso));
  }

  async tg(chatId, text) {
    const token = this.env.WATCH_TG_TOKEN;
    try {
      const res = await this.fetchImpl(`https://api.telegram.org/bot${token}/sendMessage`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ chat_id: chatId, text, disable_web_page_preview: true }),
        signal: AbortSignal.timeout(10000),
      });
      if (res.status !== 200) return { ok: false };
      const j = await res.json();
      return { ok: j && j.ok === true, message_id: j && j.result ? j.result.message_id : undefined };
    } catch (_) {
      return { ok: false };
    }
  }

  async observe(name) {
    const label = name.slice(0, -3);
    const url = `https://nic.es/sgnd/dominio/publicBuscarDominios.action?tDominio.nombreDominio=${encodeURIComponent(label)}&flag=activado`;
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), 15000);
    try {
      const res = await this.fetchImpl(url, { headers: { "User-Agent": UA, Accept: "text/html" }, signal: ac.signal });
      if (res.status !== 200) return { result: "unknown", reason: `http ${res.status}` };
      const result = parseAvailability(await res.text(), name);
      return result === "unknown" ? { result, reason: "parse" } : { result };
    } catch (e) {
      return { result: "unknown", reason: (e && e.name) || "Error" };
    } finally {
      clearTimeout(timer);
    }
  }

  async run(nowIso) {
    if (this.busy) return { skipped: "busy" };
    this.busy = true;
    try {
      return await this.runInner(nowIso);
    } finally {
      this.busy = false;
    }
  }

  async runInner(nowIso) {
    const env = this.env;
    const now = new Date(nowIso);
    const { names, invalid } = parseNames(env.WATCH_DOMAINS);
    if (!names.length || !env.WATCH_TG_TOKEN || !env.WATCH_TG_CHAT_ID) return { skipped: "config" };
    const cfg = { fastFrom: env.WATCH_FAST_FROM, fastTo: env.WATCH_FAST_TO };
    if (!due(now, cfg)) return { skipped: "not_due" };

    const st = this.ctx.storage;
    const keys = new Map();
    for (const n of names) keys.set(n, await keyFor(n));
    const current = new Set(keys.values());
    const stored = await st.list({ prefix: "n:" });
    for (const k of stored.keys()) if (!current.has(k)) await st.delete(k);

    const chat = env.WATCH_TG_CHAT_ID;
    const crit = env.WATCH_TG_CRITICAL_CHAT_ID;
    const summary = { checked: 0, free: 0, taken: 0, unknown: 0, invalid, sent: [], critical_failed: 0 };

    for (const name of names) {
      const key = keys.get(name);
      const prev = (await st.get(key)) || null;
      const obs = await this.observe(name);
      summary.checked++;
      summary[obs.result]++;
      const { next, messages } = step(prev, obs, now, cfg, name);
      let allOk = true;
      for (const m of messages) {
        const primaryId = m.critical && crit ? crit : chat;
        let r = await this.tg(primaryId, m.text);
        if (m.critical && crit) {
          const r2 = await this.tg(chat, m.text);
          if (!r.ok) summary.critical_failed++;
          // Delivered if any chat accepted it, so a broken critical chat cannot loop.
          if (!r.ok && r2.ok) r = r2;
        }
        if (!r.ok) allOk = false;
        summary.sent.push({ kind: m.kind, ok: r.ok, message_id: r.message_id });
      }
      if (allOk) await st.put(key, next);
      else await st.put(key, { ...(prev || {}), lastCheck: next.lastCheck, errors: next.errors });
    }
    console.log(JSON.stringify(summary));
    return summary;
  }
}
