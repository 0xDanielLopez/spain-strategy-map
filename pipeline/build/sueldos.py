"""sueldos.json: pay of the public sector (Gobierno, policía, justicia, funcionarios, cargos autonómicos, salario medio por
sector) from the hand-typed tables of data/sueldos/tablas.yaml, plus what the town halls paid their mayors (ISPA 2025).

tablas.yaml is a list of rows. Each row is a block of `key: value` lines starting with "- ". Every value is a JSON value
(a string in double quotes, a number, an object): JSON is a subset of YAML, and this parser (standard library only) reads
exactly that. Lines starting with "#" are comments. A row:

    grupo, cuerpo, cargo, importe_anual (gross EUR/year), ano, fuente (a source id of sources.json), url (the document),
    comprobado (the literal text read in the document), and optionally ccaa (INE code), componentes
    ({base, destino, especifico}), nota, poblacion_min, poblacion_max, dedicacion.

`comprobado` may hold several segments separated by " || "; a segment can start with "file.ext: " when it comes from
another cached document of the project (data/raw/*/file.ext). `verify_comprobado` re-reads each segment in the cached
documents (when they are there) and the tests run it.

Rows with `grupo: "Tope local"` are the legal cap of the local cargos by population band (Ley 31/2022, DA 27) and go to
`alcaldes.tope_por_tramo`. An entry `- omitida: ...` / `motivo: ...` is a number left out and why (`omitidas`).

Format of web/data/sueldos.json: see docs/DATA_CONTRACTS.md "sueldos.json". Writes only that file (and prints the rows left
out). The mayors' own pay per municipality is in simple.json (indicator mayor_pay), not here.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import statistics
import subprocess
from pathlib import Path

from ..core.fetch import read_manifest
from ..core.paths import DATA, RAW
from ..core.store import load_interim, load_interim_payload, write_web
from ..sources.ispa import dates_text

REQUIRES = ["ispa"]
PRODUCES = ["sueldos.json"]

TABLAS = DATA / "sueldos" / "tablas.yaml"
MAX_BYTES = 60_000
SEP = " || "
TOPE_GROUP = "Tope local"
GROUPS = [  # yaml `grupo` -> (id, title, note)
    ("Gobierno", "gobierno", "Gobierno de España",
     "Retribuciones fijadas por el Estado, en euros brutos al año, con efectos de 1 de enero de 2026."),
    ("Policía", "policia", "Policía",
     "Mossos d'Esquadra: tablas de la Generalitat, bruto anual sin trienios. Guardia Civil y Policía Nacional: es un suelo "
     "calculado (sueldo base y destino de 2026, componente general del específico de 2005 sin actualizar, sin complemento "
     "singular, productividad ni trienios), no el sueldo real."),
    ("Justicia", "justicia", "Justicia", "Solo el sueldo base de jueces y fiscales: falta el complemento de destino y el específico."),
    ("Funcionarios", "funcionarios", "Funcionarios",
     "Sueldo base, complemento de destino y medias de las comunidades autónomas. Son piezas sueltas: no suman un sueldo."),
    ("Cargos autonómicos", "cargos_autonomicos", "Cargos autonómicos",
     "Lo que cobraron en 2024 el presidente, el vicepresidente y los consejeros de cada comunidad, por persona. Sin País Vasco."),
    ("Salario medio por sector", "salario_sector", "Salario medio por sector",
     "Salario medio bruto anual de 2024 por sección de actividad. Educación y sanidad mezclan empleo público y privado."),
]
GROUP_BY_NAME = {g[0]: g for g in GROUPS}
ROW_KEYS = {"grupo", "cuerpo", "cargo", "importe_anual", "ano", "fuente", "url", "comprobado", "ccaa", "componentes", "nota",
            "poblacion_min", "poblacion_max", "dedicacion"}
REQUIRED = ("grupo", "cuerpo", "cargo", "importe_anual", "ano", "fuente", "url", "comprobado")
# The credit each publisher asks for (the long licence text is in sources.json); the ISPA one carries the date of the file.
CREDITS = {
    "hacienda_sepg": "Origen de los datos: Ministerio de Hacienda.",
    "gencat_mossos": "Generalitat de Catalunya, Departament d'Economia i Finances (Llicència oberta d'ús d'informació - Catalunya).",
    "boe_sueldos": "Basado en datos de la Agencia Estatal Boletín Oficial del Estado. Textos consolidados meramente informativos.",
    "ine_salarios": "Elaboración propia con datos extraídos del sitio web del INE: www.ine.es.",
}
MAYOR_NOTE = ("Total percibido por el alcalde en 2024 (retribuciones y asistencias, bruto). Es el pago de una persona "
              "identificable: ISPA no publica nombres y aquí no se añaden.")


def parse_tablas(text: str) -> tuple[list[dict], list[dict]]:
    """(rows, omitidas) from the text of tablas.yaml (see the module docstring for the format)."""
    items: list[dict] = []
    for n, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^(- |  )([a-z_]+): (.*)$", line)
        if not m:
            raise ValueError(f"tablas.yaml line {n}: cannot read {line[:60]!r}")
        if m.group(1) == "- ":
            items.append({})
        elif not items:
            raise ValueError(f"tablas.yaml line {n}: a value before the first '- '")
        try:
            value = json.loads(m.group(3))
        except ValueError as exc:
            raise ValueError(f"tablas.yaml line {n}: the value is not JSON ({exc})") from exc
        if m.group(2) in items[-1]:
            raise ValueError(f"tablas.yaml line {n}: repeated key {m.group(2)!r}")
        items[-1][m.group(2)] = value
    rows = [i for i in items if "omitida" not in i]
    omitidas = [{"que": i["omitida"], "motivo": i.get("motivo", "")} for i in items if "omitida" in i]
    for i, r in enumerate(rows, 1):
        missing = [k for k in REQUIRED if k not in r]
        extra = sorted(set(r) - ROW_KEYS)
        if missing or extra:
            raise ValueError(f"tablas.yaml row {i} ({r.get('cargo')!r}): missing {missing}, unknown {extra}")
    return rows, omitidas


# ---------------------------------------------------------------- reading the cached documents


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def document_text(path: Path) -> str | None:
    """The text of a cached document as the `comprobado` lines were read, whitespace squashed; None if it cannot be read
    here (no pdftotext). PDF: pdftotext -layout. HTML: tags stripped. XLSX: each row's non-empty cells joined by a space.
    JSON: one line per record (Mossos: the columns categoria, grup, nivell, sou, complement_de_destinaci, complement_espec_fic,
    total_anual joined by " | "; INE: code, name, year, value)."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        if not shutil.which("pdftotext"):
            return None
        out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True).stdout
        return _squash(out)
    if suffix == ".html":
        t = path.read_text(encoding="utf-8", errors="replace")
        t = re.sub(r"(?is)<(script|style).*?</\1>", "", t)
        return _squash(html.unescape(re.sub(r"<[^>]+>", " ", t)))
    if suffix == ".xlsx":
        from ..sources.auf import read_sheet
        rows = read_sheet(path, "Hoja1")
        return "\n".join(" ".join(c for c in r if c) for r in rows)
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        lines = []
        for rec in data if isinstance(data, list) else []:
            if "categoria" in rec:
                keys = ("categoria", "grup", "nivell", "sou", "complement_de_destinaci", "complement_espec_fic", "total_anual")
                lines.append(" | ".join(str(rec.get(k)) for k in keys))
            elif "Nombre" in rec:
                for d in rec.get("Data", []):
                    lines.append(f"{rec.get('COD')} {rec['Nombre']} {d.get('Anyo')} {d.get('Valor')}")
        return "\n".join(lines)
    return None


def raw_file(filename: str | None = None, url: str | None = None, raw: Path = RAW) -> Path | None:
    """Path of a cached raw file, by its file name or by the URL it was downloaded from (manifests of data/raw/*)."""
    if not raw.exists():
        return None
    for folder in sorted(p for p in raw.iterdir() if p.is_dir()):
        for name, entry in read_manifest(folder.name).items():
            if (filename is not None and name == filename) or (url is not None and entry.get("url") == url):
                path = folder / name
                if path.exists():
                    return path
    return None


def verify_comprobado(rows: list[dict], raw: Path = RAW) -> tuple[int, list[str]]:
    """Re-read every `comprobado` segment in the cached documents. Returns (segments checked, problems). A row whose
    document is not cached (or cannot be read here) is skipped, not failed."""
    cache: dict[Path, str | None] = {}
    checked, problems = 0, []
    for r in rows:
        for seg in r["comprobado"].split(SEP):
            m = re.match(r"^([\w.-]+\.(?:pdf|html|xlsx|json)): (.*)$", seg, re.S)
            filename, literal = (m.group(1), m.group(2)) if m else (None, seg)
            path = raw_file(filename, None if filename else r["url"], raw)
            if path is None:
                continue
            if path not in cache:
                cache[path] = document_text(path)
            doc = cache[path]
            if doc is None:
                continue
            checked += 1
            if suffix_is_lines(path):  # a literal must sit inside one record
                found = any(_squash(literal) in _squash(line) for line in doc.splitlines())
            else:
                found = _squash(literal) in doc
            if not found:
                problems.append(f"{r['cargo']}: «{literal[:80]}» is not in {path.name}")
    return checked, problems


def suffix_is_lines(path: Path) -> bool:
    """XLSX and JSON texts keep one record per line."""
    return path.suffix.lower() in (".xlsx", ".json")


# ---------------------------------------------------------------- building


def output_row(r: dict, doc: int, notas: list[str]) -> dict:
    """A row of a group. `nota` is an index into the top-level `notas` (the same note is on many rows)."""
    out = {"cuerpo": r["cuerpo"], "cargo": r["cargo"], "importe": r["importe_anual"], "ano": r["ano"]}
    for k in ("ccaa", "componentes"):
        if k in r:
            out[k] = r[k]
    if "nota" in r:
        if r["nota"] not in notas:
            notas.append(r["nota"])
        out["nota"] = notas.index(r["nota"])
    out["fuente"] = r["fuente"]
    out["doc"] = doc
    out["comprobado"] = r["comprobado"]
    return out


def tope_row(r: dict) -> dict:
    out = {"tramo": r["cargo"], "tope": r["importe_anual"], "ano": r["ano"]}
    for k, name in (("poblacion_min", "desde"), ("poblacion_max", "hasta"), ("dedicacion", "dedicacion")):
        if k in r:
            out[name] = r[k]
    out["fuente"] = r["fuente"]
    return out


def mayors_summary(ispa: dict) -> dict:
    """The `alcaldes` block without the tope: counts and the median over the town halls that sent data (zeros included)."""
    totals = [a["total"] for a in ispa["alcaldes"]]
    by_ded: dict[str, int] = {}
    for a in ispa["alcaldes"]:
        by_ded[a["dedicacion"] or "sin dato"] = by_ded.get(a["dedicacion"] or "sin dato", 0) + 1
    return {"ano": ispa["ano"], "n_con_dato": len(totals), "n_sin_remitir": len(ispa["sin_remitir"]),
            "mediana": round(statistics.median(totals), 2), "maximo": max(totals),
            "por_dedicacion": dict(sorted(by_ded.items())), "nota": MAYOR_NOTE}


def build_doc(rows: list[dict], omitidas: list[dict], ispa: dict, sources: list[dict]) -> dict:
    """The content of sueldos.json from parsed rows, the ISPA interim and the source records of the registry."""
    docs: list[dict] = []
    notas: list[str] = []
    doc_index: dict[str, int] = {}
    grupos = {name: {"id": gid, "titulo": title, "nota": note, "filas": []} for name, gid, title, note in GROUPS}
    topes = []
    for r in rows:
        if r["grupo"] == TOPE_GROUP:
            topes.append(tope_row(r))
            doc_index.setdefault(r["url"], len(docs))
            if doc_index[r["url"]] == len(docs):
                docs.append({"fuente": r["fuente"], "url": r["url"]})
            continue
        if r["grupo"] not in grupos:
            raise ValueError(f"unknown grupo {r['grupo']!r}")
        if r["url"] not in doc_index:
            doc_index[r["url"]] = len(docs)
            docs.append({"fuente": r["fuente"], "url": r["url"]})
        grupos[r["grupo"]]["filas"].append(output_row(r, doc_index[r["url"]], notas))
    alcaldes = mayors_summary(ispa) | {"tope_por_tramo": topes,
                                       "tope_nota": "Tope legal de 2023 (Ley 31/2022, disposición adicional 27, Presupuestos de 2023 prorrogados); "
                                                    "no es lo que se paga: el pago real está en el indicador del mapa."}
    used = {r["fuente"] for r in rows} | {"ispa"}
    out_sources = [{"id": s["id"], "editor": s["publisher"], "vintage": s.get("vintage")} for s in sources if s["id"] in used]
    lm = ispa.get("last_modified")
    when = dates_text(ispa.get("files_last_modified") or {})  # each ISPA file has its own date
    creditos = [f"Origen de los datos: Ministerio para la Transformación Digital y de la Función Pública (ISPA 2025, retribuciones de "
                f"{ispa['ano']}). Última actualización de los ficheros: {when}."] + [CREDITS[i] for i in sorted(used) if i in CREDITS]
    return {"meta": {"sources": out_sources, "creditos": creditos, "updated": lm,
                     "nota": "Euros brutos al año. Cada fila lleva el año de su dato y la fuente; `comprobado` es el texto literal leído en el documento."},
            "grupos": [grupos[g[0]] for g in GROUPS], "notas": notas, "documentos": docs, "alcaldes": alcaldes, "omitidas": omitidas}


def source_records(ids: set[str]) -> list[dict]:
    from ..sources import SOURCES
    out = []
    for src in SOURCES:
        if src.id in ids:
            try:
                vintage = load_interim_payload(src.id).get("vintage")
            except FileNotFoundError:
                vintage = None
            out.append({**src.info.to_dict(), "vintage": vintage})
    return out


def build() -> None:
    rows, omitidas = parse_tablas(TABLAS.read_text(encoding="utf-8"))
    ispa = load_interim("ispa")
    doc = build_doc(rows, omitidas, ispa, source_records({r["fuente"] for r in rows} | {"ispa"}))
    size = len(json.dumps(doc, separators=(",", ":"), allow_nan=False).encode())  # as write_web writes it (ASCII escapes)
    if size > MAX_BYTES:
        raise RuntimeError(f"sueldos.json is {size / 1e3:.0f} kB, over the {MAX_BYTES / 1e3:.0f} kB limit")
    checked, problems = verify_comprobado(rows)
    for p in problems:
        print(f"    ! comprobado: {p}")
    write_web("sueldos.json", doc)
    n = sum(len(g["filas"]) for g in doc["grupos"])
    print(f"    {n} filas en {len(doc['grupos'])} grupos, {len(doc['alcaldes']['tope_por_tramo'])} tramos de tope; "
          f"{checked} citas literales releídas en los documentos, {len(problems)} sin encontrar")
    for o in omitidas:
        print(f"    omitida: {o['que']} ({o['motivo']})")
