"""Checks every TV signal of web/data/canales.json the way a page of this site would play it.

For each `tv[]` row: GET the `hls` address with the site's Origin; it must answer 200 with a playlist (#EXTM3U).
A master playlist is followed to its first variant, and the first media segment is asked for its first bytes,
because hls.js needs every step to answer, and to answer with CORS. Result per channel:
  ok       every step answers, with Access-Control-Allow-Origin for the site
  nocors   every step answers, but some step without CORS (plays only where HLS is native, e.g. Safari)
  dead     some step fails (HTTP error, timeout, not a playlist); `why` says which and how

The rows probed are the TV channels the builder would keep BEFORE leaving out the no-signal ones (`tv_candidates` of
pipeline/build/canales.py, from the cached interim), not web/data/canales.json, so a rerun re-tests the excluded channels too.

Usage: uv run python tools/probe_canales.py [out.json] [--list]
         probes and prints a summary; out.json (optional) gets the full result;
         --list (re)writes data/canales/sin_senal.json with the `dead` addresses (the builder leaves them out).
       uv run python tools/probe_canales.py --from probe.json [--list-path file]
         no probing: writes the list from a saved result (always writes it).
Run it from a connection in Spain: some channels are geo-blocked (`geo`).
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pipeline.build import canales as builder  # noqa: E402
from pipeline.core.store import load_interim_payload  # noqa: E402

LIST_FILE = builder.NO_SIGNAL_FILE
NOTE = "Señales de TV que no se reprodujeron desde la web en la última prueba (tools/probe_canales.py); el generador las deja fuera."
ORIGIN = "https://0xdaniellopez.github.io"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TIMEOUT = 12


def _get(url: str, first_bytes: int | None = None) -> tuple[int, dict, bytes]:
    headers = {"Origin": ORIGIN, "User-Agent": UA, "Accept": "*/*"}
    if first_bytes:
        headers["Range"] = f"bytes=0-{first_bytes - 1}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        body = r.read(first_bytes or 2_000_000)
        return r.status, {k.lower(): v for k, v in r.headers.items()}, body


def _cors(headers: dict) -> bool:
    return headers.get("access-control-allow-origin", "") in ("*", ORIGIN)


def _first_uri(playlist: str, base: str) -> str | None:
    for line in playlist.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return urljoin(base, line)
    return None


def probe(url: str) -> dict:
    steps = []
    try:
        cur = url
        for depth in range(3):  # master -> variant -> segment (a variant may itself point to another playlist)
            status, headers, body = _get(cur)
            text = body.decode("utf-8", "replace")
            steps.append(_cors(headers))
            if not text.lstrip("﻿").startswith("#EXTM3U"):
                return {"state": "dead", "why": f"step {depth + 1}: not a playlist (HTTP {status})"}
            nxt = _first_uri(text, cur)
            if nxt is None:
                return {"state": "dead", "why": f"step {depth + 1}: empty playlist"}
            if "#EXT-X-STREAM-INF" in text:
                cur = nxt
                continue
            status, headers, _ = _get(nxt, first_bytes=1024)
            steps.append(_cors(headers))
            if status not in (200, 206):
                return {"state": "dead", "why": f"segment: HTTP {status}"}
            break
        else:
            return {"state": "dead", "why": "playlist chain too deep"}
    except urllib.error.HTTPError as e:
        return {"state": "dead", "why": f"step {len(steps) + 1}: HTTP {e.code}"}
    except Exception as e:  # timeout, DNS, TLS, connection reset
        return {"state": "dead", "why": f"step {len(steps) + 1}: {type(e).__name__}"}
    return {"state": "ok" if all(steps) else "nocors"}


def write_list(result: dict, path: Path) -> list[str]:
    """Writes the list of addresses of the `dead` channels (not `nocors`), sorted and unique, keyed by address on purpose."""
    dead = sorted({c["hls"] for c in result["channels"] if c["state"] == "dead"})
    doc = {"note": NOTE, "probed": result["probed"], "origin": result["origin"], "hls": dead}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return dead


def run_probe() -> dict:
    payload = load_interim_payload("tdtchannels")["data"]
    cands = builder.tv_candidates(payload)
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda c: probe(c[2]), cands))
    channels = [{"n": i, "name": c[1]["name"].strip(), "hls": c[2], "geo": c[3].get("geo2") or None, **res} for i, (c, res) in enumerate(zip(cands, results), 1)]
    out = {"probed": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "list_date": payload["list_date"], "origin": ORIGIN, "channels": channels}
    out["counts"] = {s: sum(1 for c in channels if c["state"] == s) for s in ("ok", "nocors", "dead")}
    return out


def main(argv: list[str]) -> None:
    args = list(argv)
    list_path = LIST_FILE
    if "--list-path" in args:
        i = args.index("--list-path")
        list_path = Path(args[i + 1])
        del args[i:i + 2]
    if "--from" in args:
        i = args.index("--from")
        result = json.loads(Path(args[i + 1]).read_text(encoding="utf-8"))
        print(f"{len(write_list(result, list_path))} dead addresses -> {list_path}")
        return
    want_list = "--list" in args
    args = [a for a in args if a != "--list"]
    out = run_probe()
    print(json.dumps(out["counts"]))
    if args:
        Path(args[0]).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if want_list:
        print(f"{len(write_list(out, list_path))} dead addresses -> {list_path}")


if __name__ == "__main__":
    main(sys.argv[1:])
