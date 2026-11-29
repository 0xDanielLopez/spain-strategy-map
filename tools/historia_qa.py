#!/usr/bin/env python3
"""Contact sheet of every cut of web/data/historia.json, as a PNG (standard library only: zlib + struct).

The shapes are drawn from the final `d` paths, so a flipped axis, an open ring or a hatch over Christian land
shows up here. Grey land that no shape covers is a gap of the data. The "zona andalusí" fill is hatched.

Usage: uv run python tools/historia_qa.py [out.png] [--cut N ...] [--cell 2.4] [--cols 4]
"""
from __future__ import annotations

import json
import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.build import historia as H  # noqa: E402
from pipeline.core.paths import INTERIM, WEB_DATA  # noqa: E402

SEA = (207, 227, 240)
LAND = (222, 216, 200)
FONT = {
    "0": "01110 10001 10011 10101 11001 10001 01110", "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111", "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010", "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110", "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110", "9": "01110 10001 10001 01111 00001 00010 01100",
    "/": "00001 00010 00010 00100 01000 01000 10000", ".": "00000 00000 00000 00000 00000 01100 01100",
    "%": "11001 11010 00010 00100 01000 01011 10011", " ": "00000 " * 6 + "00000", "-": "00000 00000 00000 11111 00000 00000 00000",
    "a": "00000 00000 01110 00001 01111 10001 01111", "C": "01110 10001 10000 10000 10000 10001 01110",
    "#": "01010 11111 01010 01010 01010 11111 01010", ":": "00000 01100 01100 00000 01100 01100 00000",
}


def hex_rgb(h: str) -> tuple[int, int, int]:
    return int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16)


def parse_path(d: str) -> list[list[tuple[float, float]]]:
    rings = []
    for sub in d.split("M")[1:]:
        nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", sub)]
        rings.append(list(zip(nums[0::2], nums[1::2])))
    return rings


def paint(img, mask, grid, colour, hatch=False):
    for j, m in enumerate(mask):
        if not m:
            continue
        row = img[j]
        for a, b in H._runs(m):
            if hatch:
                for i in range(a, b):
                    if (i + j) % 6 < 3:
                        row[i * 3 : i * 3 + 3] = bytes(colour)
                    else:
                        row[i * 3 : i * 3 + 3] = bytes(min(255, int(c * 0.55 + 255 * 0.45)) for c in colour)
            else:
                row[a * 3 : b * 3] = bytes(colour) * (b - a)


def text(img, x, y, s, scale=2, colour=(20, 20, 20)):
    for ch in s:
        g = FONT.get(ch, FONT[" "]).split()
        for r, line in enumerate(g):
            for c, bit in enumerate(line):
                if bit == "1":
                    for dy in range(scale):
                        for dx in range(scale):
                            px, py = x + c * scale + dx, y + r * scale + dy
                            if 0 <= py < len(img) and 0 <= px * 3 < len(img[0]) - 2:
                                img[py][px * 3 : px * 3 + 3] = bytes(colour)
        x += 6 * scale


def render_cut(grid, cut, land_masks, colours, state="entidades"):
    img = [bytearray(bytes(SEA) * grid.w) for _ in range(grid.h)]
    paint(img, land_masks, grid, LAND)
    ents = cut[state] if state == "entidades" else cut["antes"]["entidades"]
    for e in ents:
        m = grid.empty()
        for ring in parse_path(e["d"]):
            m = [a ^ b for a, b in zip(m, H.raster_ring(grid, grid.to_cells(ring)))]
        col = hex_rgb(colours[e["linaje"]])
        paint(img, m, grid, col, hatch=e.get("relleno", False))
        edge = H.m_sub(m, H.m_erode(grid, m))
        paint(img, edge, grid, tuple(int(c * 0.55) for c in col))
    return img


def write_png(path, rows, w, h):
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    Path(path).write_bytes(png)


def main(argv):
    out = "historia-qa.png"
    only, cell, cols = [], 2.4, 4
    it = iter(argv)
    for a in it:
        if a == "--cut":
            only.append(int(next(it)))
        elif a == "--cell":
            cell = float(next(it))
        elif a == "--cols":
            cols = int(next(it))
        else:
            out = a
    doc = json.loads((WEB_DATA / "historia.json").read_text(encoding="utf-8"))
    zp = WEB_DATA / H.ZONAS_FILE  # traced zones: their paths live in a separate file
    zd = json.loads(zp.read_text(encoding="utf-8"))["d"] if zp.exists() else {}
    for c in doc["cortes"]:
        for e in c["entidades"] + ((c.get("antes") or {}).get("entidades") or []):
            if e.get("ext"):
                e["d"] = zd[e["ext"]]
    interim = json.loads((INTERIM / "ohm_historia.json").read_text(encoding="utf-8"))["data"]
    tf, _, _ = H.load_box_transform()
    to_box = H.make_projector(tf)
    big, _ = H.make_grid(to_box)
    grid = H.Grid(big.x0, big.y0, int(big.w * big.cell / cell), int(big.h * big.cell / cell), cell)
    land = grid.empty()
    for key in ("peninsula", "islas", "francia"):
        land = H.m_or(land, H.raster_rings(grid, to_box, interim["land"][key]))
    cuts = [c for c in doc["cortes"] if not only or c["id"] in only]
    tiles = []
    for c in cuts:
        states = [("entidades", c["year"], c["label"], c.get("cobertura_relleno", c["cobertura"]))]
        if c.get("antes"):
            states.insert(0, ("antes", c["year"], c["antes"]["fecha"], c["antes"]["cobertura"]))
        for st, year, label, cov in states:
            img = render_cut(grid, c, land, doc["linajes"], st)
            text(img, 6, 6, f"#{c['id']} {label}", 3)
            text(img, 6, 30, f"{cov * 100:.0f}%", 2)
            tiles.append(img)
    rows_n = (len(tiles) + cols - 1) // cols
    pad = 6
    W, Hh = cols * (grid.w + pad) + pad, rows_n * (grid.h + pad) + pad
    sheet = [bytearray(bytes((250, 250, 250)) * W) for _ in range(Hh)]
    for k, img in enumerate(tiles):
        ox, oy = pad + (k % cols) * (grid.w + pad), pad + (k // cols) * (grid.h + pad)
        for j, row in enumerate(img):
            sheet[oy + j][ox * 3 : (ox + grid.w) * 3] = row
    write_png(out, sheet, W, Hh)
    print(f"{out}: {len(tiles)} tiles, {W} x {Hh} px")


if __name__ == "__main__":
    main(sys.argv[1:])
