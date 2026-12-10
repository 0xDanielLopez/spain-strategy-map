"""Writes the shared shell (sidebar with search, "Ver también" and navigation; theme script; strip buttons) into the document pages.

The shell looks like mapa.html: see web/shell/shell.css and web/shell/shell.js. This tool owns four marked blocks in each MIGRATED page
and rewrites only them, so a page can be migrated one at a time:
  <!-- shell:theme:start --> ... <!-- shell:theme:end -->  theme script (before the first paint), color-scheme and theme-color metas
  <!-- shell:head:start --> ... <!-- shell:head:end -->    font preload, shell.css (after the page CSS) and shell.js, before </head>
  <!-- shell:side:start --> ... <!-- shell:side:end -->    the sidebar and the drawer scrim, right after the skip link
  <!-- shell:bar:start --> ... <!-- shell:bar:end -->      page name and the phone buttons, at the end of <header class="top">
It also adds the class "sh" to <body>. mapa.html keeps its own shell (tests/test_shell.py checks that its navigation is the same).

    python tools/shell.py                      # rewrite the blocks of every page that already has them
    python tools/shell.py --page sueldos.html  # migrate one more page (PAGES has its settings)
    python tools/shell.py --check              # exit 1 if a migrated page is not what this tool writes
"""

from __future__ import annotations

import html
import re
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
CSS_V = 2  # ?v= of shell/shell.css
JS_V = 1  # ?v= of shell/shell.js (a page that imports it must use the same)
ICONS_V = 9  # ?v= of icons/lucide-sprite.svg, the same as mapa.html
FONT = "fonts/geist/Geist-Variable.woff2?v=1"

# Destinations: key -> (label, icon, href, href with a municipality or None). "{m}" is the INE code.
DEST = {
    "map": ("Mapa", "map", "mapa.html", "mapa.html#m={m}"),
    "sat": ("Satélite", "satellite", "satelite.html", "satelite.html#m={m}"),
    "cmp": ("Comparar municipios", "arrow-left-right", "comparar.html", "comparar.html#m={m}"),
    "muni": ("Ficha de municipio", "id-card", "municipio.html", "municipio.html#m={m}"),
    "card": ("Tarjeta para compartir", "share-2", "tarjeta.html", "tarjeta.html#m={m}"),
    "strat": ("Mapa de estrategia", "map", "estrategia.html", None),
    "gasto-es": ("Gasto municipal", "landmark", "gasto-espana.html", "gasto-espana.html#m={m}"),
    "gasto": ("Gasto de Sevilla", "landmark", "gasto.html", None),
    "sueldos": ("Sueldos públicos", "wallet", "sueldos.html", "sueldos.html#m={m}"),
    "transp": ("Transparencia", "eye", "mapa.html#v=transparencia", None),
    "flota": ("Flota del Estado", "plane", "flota.html", None),
    "serv": ("Servicios", "hospital", "servicios.html", "servicios.html#m={m}"),
    "live": ("En directo", "radio", "directo.html", None),
    "tv": ("TV y radio", "radio", "tv.html", None),
    "hist": ("Historia de la península", "scroll-text", "historia.html#h=722", None),
    "elec": ("Elecciones", "vote", "mapa.html#v=elecciones&ey=c2023", None),
    "terr": ("Terrorismo", "shield-alert", "terrorismo.html", "terrorismo.html#m={m}"),
    "pers": ("Personajes", "star", "personajes.html", "personajes.html#m={m}"),
    "city": ("Sevilla por dentro", "building-2", "ciudad.html#c=41091", None),
    "3d": ("Vista 3D", "mountain", "vista3d.html", None),
    # only in "Ver también"
    "map-ly": ("Hospitales y centrales en el mapa", "layers", "mapa.html#ly=hospitals,nuclear", None),
    "muni-sev": ("Ficha de Sevilla", "id-card", "municipio.html#m=41091", None),
    "map-sev": ("Sevilla en el mapa", "map", "mapa.html#m=41091&sec=1", None),
    "map-full": ("Mapa a pantalla completa", "map", "mapa.html", None),
}
# The navigation, in the order and groups of mapa.html.
NAV = [
    ("Explorar", ["map", "sat", "cmp", "muni", "card", "strat"]),
    ("Dinero público", ["gasto-es", "gasto", "sueldos", "transp", "flota"]),
    ("Servicios y movilidad", ["serv", "live", "tv"]),
    ("Historia y memoria", ["hist", "elec", "terr", "pers"]),
    ("Ciudades", ["city", "3d"]),
]
FOOT = [("Fuentes", "database", "index.html#fuentes"), ("Portada", "house", "./")]

# Migrated pages: active navigation item and the "Ver también" links. nohash: the page never takes #m= (index.html).
# search "page": the page owns its search box (ids q / q-list, wired by the page script); the sidebar only gives it its place.
PAGES = {
    "index.html": {"active": None, "here": ("Portada", "house"), "also": ["map-full", "muni", "cmp", "gasto-es"], "nohash": True},
    "municipio.html": {"active": "muni", "also": ["map", "cmp", "card", "sueldos", "gasto-es"], "search": "page"},
    "ciudad.html": {"active": "city", "also": ["gasto", "3d", "muni-sev", "map-sev"]},
    "comparar.html": {"active": "cmp", "also": ["muni", "card", "map"]},
    "tarjeta.html": {"active": "card", "also": ["muni", "cmp", "map"]},
    "gasto-espana.html": {"active": "gasto-es", "also": ["gasto", "sueldos", "transp", "muni"]},
    "gasto.html": {"active": "gasto", "also": ["gasto-es", "city", "muni-sev"]},
    "sueldos.html": {"active": "sueldos", "also": ["gasto-es", "transp", "muni"]},
    "servicios.html": {"active": "serv", "also": ["live", "map-ly", "muni"]},
    "directo.html": {"active": "live", "also": ["serv", "map"]},
    "tv.html": {"active": "tv", "also": ["live", "serv", "map"]},
    "historia.html": {"active": "hist", "also": ["pers", "elec", "terr"]},
    "personajes.html": {"active": "pers", "also": ["hist", "terr", "muni"]},
    "terrorismo.html": {"active": "terr", "also": ["hist", "pers", "muni"]},
    "vista3d.html": {"active": "3d", "also": ["city", "map"]},
    "flota.html": {"active": "flota", "also": ["transp", "live", "gasto-es"]},
    "satelite.html": {"active": "sat", "also": ["map", "muni", "3d"]},
}

MARK = "<!-- shell:%s:%s -->"


def icon(name: str, cls: str = "sh-ic") -> str:
    return f'<svg class="{cls}" aria-hidden="true"><use href="icons/lucide-sprite.svg?v={ICONS_V}#i-{name}"/></svg>'


def link(key: str, active: str | None, page: str) -> str:
    label, ic, href, mhref = DEST[key]
    if page == "index.html" and href == "index.html#fuentes":
        href = "#fuentes"
    cur = ' aria-current="page"' if key == active else ""
    m = f' data-mhref="{html.escape(mhref)}"' if mhref and not PAGES[page].get("nohash") else ""
    return f'<a class="sh-a" href="{html.escape(href)}"{m}{cur}>{icon(ic)}{html.escape(label)}</a>'


def theme_block() -> str:
    return "\n".join([
        MARK % ("theme", "start"),
        '  <script>(function () { var t = "dark", d = document.documentElement; try { var v = localStorage.getItem("theme"); if (v === "light" || v === "dark") t = v; } catch (e) {} d.setAttribute("data-theme", t); d.classList.add("sh-js"); })();</script>',
        '  <meta name="color-scheme" content="dark light">',
        '  <meta name="theme-color" content="#101214" id="sh-tcolor">',
        "  " + MARK % ("theme", "end"),
    ])


def head_block() -> str:
    return "\n".join([
        MARK % ("head", "start"),
        f'  <link rel="preload" href="{FONT}" as="font" type="font/woff2" crossorigin>',
        f'  <link rel="stylesheet" href="shell/shell.css?v={CSS_V}">',
        f'  <script type="module" src="shell/shell.js?v={JS_V}"></script>',
        "  " + MARK % ("head", "end"),
    ])


def side_block(page: str) -> str:
    cfg = PAGES[page]
    active = cfg.get("active")
    nohash = ' data-nohash=""' if cfg.get("nohash") else ""
    out = [MARK % ("side", "start"), f'<aside class="sh-side" id="sh-side" aria-label="Navegación"{nohash}>']
    out.append('<div class="sh-top"><a class="sh-word" href="./">España, municipio a municipio</a>'
               f'<button type="button" class="sh-ib" id="sh-theme" aria-label="Cambiar el tema" title="Cambiar el tema">{icon("sun", "sh-ic sh-sun")}{icon("moon", "sh-ic sh-moon")}</button>'
               f'<button type="button" class="sh-ib" id="sh-close" aria-label="Cerrar el menú">{icon("x")}</button></div>')
    q, ql, extra = ("q", "q-list", " suggest") if cfg.get("search") == "page" else ("sh-q", "sh-q-list", "")
    out.append(f'<div class="sh-search" role="search">{icon("search", "sh-ic sh-qi")}'
               f'<input id="{q}" type="search" placeholder="Busca tu municipio" autocomplete="off" spellcheck="false" aria-label="Busca tu municipio" '
               f'aria-keyshortcuts="Control+K /" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="{ql}">'
               f'<kbd aria-hidden="true">/</kbd><ul class="sh-list{extra}" id="{ql}" role="listbox" aria-label="Municipios encontrados" hidden></ul>'
               + ('' if cfg.get("search") == "page" else '<div class="sh-sr" id="sh-live" aria-live="polite"></div>') + '</div>')
    out.append('<nav class="sh-onpage" id="sh-onpage" aria-label="En esta página"></nav>')
    if cfg.get("also"):
        out.append('<nav class="sh-also" aria-labelledby="sh-also-h"><h5 id="sh-also-h">Ver también</h5>'
                   + "".join(link(k, None, page) for k in cfg["also"]) + "</nav>")
    out.append('<nav class="sh-nav" aria-label="Más vistas">')
    for title, keys in NAV:
        out.append(f"<div><h5>{html.escape(title)}</h5>" + "".join(link(k, active, page) for k in keys) + "</div>")
    out.append("</nav>")
    foot = "".join(
        f'<a class="sh-a" href="{"#fuentes" if (page == "index.html" and h == "index.html#fuentes") else h}">{icon(ic)}{html.escape(lab)}</a>'
        for lab, ic, h in FOOT)
    out.append(f'<div class="sh-foot">{foot}<p class="sh-code"><a href="https://github.com/0xDanielLopez/spain-strategy-map" rel="noopener">Código abierto</a> '
               '(<a href="https://github.com/0xDanielLopez/spain-strategy-map/blob/main/LICENSE" rel="noopener">licencia MIT</a>) · '
               '<a href="https://github.com/0xDanielLopez/spain-strategy-map/blob/main/PRIVACY.md" rel="noopener">Privacidad</a></p></div>')
    out.append("</aside>")
    out.append('<div class="sh-scrim" id="sh-scrim" hidden></div>')
    out.append(MARK % ("side", "end"))
    return "\n".join(out)


def bar_block(page: str) -> str:
    cfg = PAGES[page]
    if cfg.get("here"):
        label, ic = cfg["here"]
    else:
        label, ic = DEST[cfg["active"]][0], DEST[cfg["active"]][1]
    return (MARK % ("bar", "start")
            + f'<span class="sh-here">{icon(ic)}{html.escape(label)}</span>'
            + f'<button type="button" class="sh-ib sh-bar-b" id="sh-msearch" aria-label="Buscar municipio">{icon("search")}</button>'
            + f'<button type="button" class="sh-ib sh-bar-b" id="sh-menu" aria-label="Abrir el menú" aria-expanded="false" aria-controls="sh-side">{icon("menu")}</button>'
            + MARK % ("bar", "end"))


def _replace_block(text: str, name: str, block: str) -> str | None:
    pat = re.compile(re.escape(MARK % (name, "start")) + r".*?" + re.escape(MARK % (name, "end")), re.S)
    if pat.search(text):
        return pat.sub(lambda _m: block, text, count=1)
    return None


def render(page: str, text: str) -> str:
    """The page with the four blocks written (inserted the first time, replaced after)."""
    # theme: after the app-redirect block if there is one, else right after <meta charset>; the old metas go
    t = _replace_block(text, "theme", theme_block())
    if t is None:
        text = re.sub(r'\n\s*<meta name="color-scheme" content="[^"]*">', "", text)
        text = re.sub(r'\n\s*<meta name="theme-color" content="[^"]*"(?: id="[^"]*")?>', "", text)
        anchor = "<!-- app-redirect:end -->" if "<!-- app-redirect:end -->" in text else '<meta charset="utf-8">'
        text = text.replace(anchor, anchor + "\n  " + theme_block(), 1)
    else:
        text = t
    t = _replace_block(text, "head", head_block())
    text = t if t is not None else text.replace("</head>", "  " + head_block() + "\n</head>", 1)
    t = _replace_block(text, "side", side_block(page))
    if t is None:
        m = re.search(r'<a class="skip"[^>]*>.*?</a>\n', text)
        if not m:
            raise SystemExit(f"{page}: no skip link to put the sidebar after")
        text = text[: m.end()] + side_block(page) + "\n" + text[m.end():]
    else:
        text = t
    t = _replace_block(text, "bar", bar_block(page))
    if t is None:
        m = re.search(r'<header class="top">.*?(</header>)', text, re.S)
        if not m:
            raise SystemExit(f'{page}: no <header class="top">')
        text = text[: m.start(1)] + bar_block(page) + "\n" + text[m.start(1):]
    else:
        text = t
    # body class "sh"
    def body(mm: re.Match) -> str:
        attrs = mm.group(1)
        cm = re.search(r'class="([^"]*)"', attrs)
        if cm:
            classes = cm.group(1).split()
            if "sh" in classes:
                return mm.group(0)
            return "<body" + attrs.replace(cm.group(0), 'class="%s"' % " ".join(classes + ["sh"])) + ">"
        return '<body class="sh"' + attrs + ">"
    return re.sub(r"<body([^>]*)>", body, text, count=1)


def migrated() -> list[str]:
    """The pages that already carry the shell (a page joins with --page)."""
    return [p for p in PAGES if (WEB / p).is_file() and MARK % ("side", "start") in (WEB / p).read_text(encoding="utf-8")]


def main(argv: list[str]) -> int:
    check = "--check" in argv
    add = [a for i, a in enumerate(argv) if i and argv[i - 1] == "--page"]
    for a in add:
        if a not in PAGES:
            raise SystemExit(f"{a}: not in PAGES")
    bad = []
    for page in sorted(set(migrated()) | set(add)):
        p = WEB / page
        old = p.read_text(encoding="utf-8")
        new = render(page, old)
        if new != old:
            if check:
                bad.append(page)
            else:
                p.write_text(new, encoding="utf-8")
                print("wrote", page)
    if bad:
        print("shell out of date (run python tools/shell.py):", ", ".join(bad))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
