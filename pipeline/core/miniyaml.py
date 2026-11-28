"""A strict reader for the small YAML subset that data/historia/cortes.yaml uses (the project is standard library only).

Supported: comments, block mappings, block sequences (also of mappings, "- key: value" and "- {a: 1}"), flow maps
and flow lists on one line ({rel: 1, nombre: "x, y"} and [1, 2]), double-quoted strings (JSON escapes), single-quoted
strings, integers, floats, true/false, null/~ and plain strings.

Anything else is an error, not a guess: tabs, anchors and aliases, tags, block scalars (| and >), multi-line flow
collections, duplicate keys. A plain string must not contain ": " or " #" or start with a quote or bracket; quote it.
"""

from __future__ import annotations

import json
import re

__all__ = ["YamlError", "loads", "load"]

_KEY = re.compile(r"""^("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[A-Za-z_][\w.-]*)\s*:(?:\s+(.*))?$""")
_INT = re.compile(r"^[+-]?\d+$")
_FLOAT = re.compile(r"^[+-]?(\d+\.\d*|\.\d+|\d+)([eE][+-]?\d+)?$")


class YamlError(ValueError):
    pass


def _strip_comment(raw: str, lineno: int) -> str:
    """Cut a trailing comment: a # at the start or after whitespace, outside quotes."""
    out, quote, i, prev = [], None, 0, " "
    while i < len(raw):
        c = raw[i]
        if quote == '"' and c == "\\":
            out.append(raw[i : i + 2])
            i += 2
            prev = "x"
            continue
        if quote:
            if c == quote:
                quote = None
        elif c in "\"'" and prev in " \t[{,:-":
            quote = c
        elif c == "#" and prev in " \t":
            break
        out.append(c)
        prev = c
        i += 1
    if quote:
        raise YamlError(f"line {lineno}: unterminated quote")
    return "".join(out)


def _scalar(tok: str, lineno: int):
    if tok[:1] == '"':
        try:
            val = json.loads(tok)
        except ValueError as exc:
            raise YamlError(f"line {lineno}: bad double-quoted string {tok!r}") from exc
        return val
    if tok[:1] == "'":
        if len(tok) < 2 or tok[-1] != "'":
            raise YamlError(f"line {lineno}: bad single-quoted string {tok!r}")
        return tok[1:-1].replace("''", "'")
    if tok in ("null", "~", ""):
        return None
    if tok == "true":
        return True
    if tok == "false":
        return False
    if _INT.match(tok):
        return int(tok)
    if _FLOAT.match(tok):
        return float(tok)
    if tok[:1] in "&*!|>%@`" or ": " in tok or " #" in tok or tok[:1] in "[{]}":
        raise YamlError(f"line {lineno}: unsupported or ambiguous plain scalar {tok!r} (quote it)")
    return tok


class _Flow:
    """Recursive descent over one-line flow collections."""

    def __init__(self, text: str, lineno: int):
        self.s, self.i, self.n = text, 0, lineno

    def err(self, msg):
        return YamlError(f"line {self.n}: {msg} in {self.s!r}")

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] == " ":
            self.i += 1

    def value(self):
        self.ws()
        if self.i >= len(self.s):
            raise self.err("unexpected end")
        c = self.s[self.i]
        if c == "{":
            return self.mapping()
        if c == "[":
            return self.sequence()
        if c in "\"'":
            j = self.i + 1
            while j < len(self.s):
                if c == '"' and self.s[j] == "\\":
                    j += 2
                    continue
                if self.s[j] == c:
                    if c == "'" and self.s[j + 1 : j + 2] == "'":
                        j += 2
                        continue
                    break
                j += 1
            else:
                raise self.err("unterminated quote")
            tok = self.s[self.i : j + 1]
            self.i = j + 1
            return _scalar(tok, self.n)
        j = self.i
        while j < len(self.s) and self.s[j] not in ",]}":
            j += 1
        tok = self.s[self.i : j].strip()
        self.i = j
        return _scalar(tok, self.n)

    def mapping(self):
        self.i += 1
        out = {}
        self.ws()
        if self.s[self.i : self.i + 1] == "}":
            self.i += 1
            return out
        while True:
            self.ws()
            m = re.compile(r"""("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[A-Za-z_][\w.-]*)\s*:\s*""").match(self.s, self.i)
            if not m:
                raise self.err("expected a key")
            key = _scalar(m.group(1), self.n) if m.group(1)[0] in "\"'" else m.group(1)
            self.i = m.end()
            if key in out:
                raise self.err(f"duplicate key {key!r}")
            out[key] = self.value()
            self.ws()
            c = self.s[self.i : self.i + 1]
            self.i += 1
            if c == "}":
                return out
            if c != ",":
                raise self.err("expected , or }")

    def sequence(self):
        self.i += 1
        out = []
        self.ws()
        if self.s[self.i : self.i + 1] == "]":
            self.i += 1
            return out
        while True:
            out.append(self.value())
            self.ws()
            c = self.s[self.i : self.i + 1]
            self.i += 1
            if c == "]":
                return out
            if c != ",":
                raise self.err("expected , or ]")


def _value(text: str, lineno: int):
    text = text.strip()
    if text[:1] in "{[":
        fl = _Flow(text, lineno)
        val = fl.value()
        fl.ws()
        if fl.i != len(text):
            raise fl.err("trailing characters")
        return val
    return _scalar(text, lineno)


def loads(text: str):
    lines = []  # (indent, content, lineno)
    for n, raw in enumerate(text.splitlines(), 1):
        lead = raw[: len(raw) - len(raw.lstrip())]
        if "\t" in lead:
            raise YamlError(f"line {n}: tabs are not allowed")
        body = _strip_comment(raw, n).rstrip()
        if not body.strip():
            continue
        lines.append((len(body) - len(body.lstrip(" ")), body.strip(), n))
    if not lines:
        return None
    pos = [0]

    def block(indent: int):
        content = lines[pos[0]][1]
        if content == "-" or content.startswith("- "):
            return sequence(indent)
        return mapping(indent)

    def sequence(indent: int):
        out = []
        while pos[0] < len(lines) and lines[pos[0]][0] == indent and (lines[pos[0]][1] == "-" or lines[pos[0]][1].startswith("- ")):
            _, content, n = lines[pos[0]]
            item = content[1:].lstrip()
            if not item:
                pos[0] += 1
                if pos[0] < len(lines) and lines[pos[0]][0] > indent:
                    out.append(block(lines[pos[0]][0]))
                else:
                    out.append(None)
            elif _KEY.match(item) and item[:1] not in "{[":
                col = indent + (len(content) - len(item))
                lines[pos[0]] = (col, item, n)
                out.append(mapping(col))
            else:
                pos[0] += 1
                out.append(_value(item, n))
        return out

    def mapping(indent: int):
        out = {}
        while pos[0] < len(lines) and lines[pos[0]][0] == indent:
            _, content, n = lines[pos[0]]
            if content == "-" or content.startswith("- "):
                break
            m = _KEY.match(content)
            if not m:
                raise YamlError(f"line {n}: expected 'key: value', got {content!r}")
            key = m.group(1)
            if key[0] in "\"'":
                key = _scalar(key, n)
            if key in out:
                raise YamlError(f"line {n}: duplicate key {key!r}")
            rest = m.group(2)
            pos[0] += 1
            if rest is None or not rest.strip():
                nxt = lines[pos[0]] if pos[0] < len(lines) else None
                if nxt and nxt[0] > indent:
                    out[key] = block(nxt[0])
                elif nxt and nxt[0] == indent and (nxt[1] == "-" or nxt[1].startswith("- ")):
                    out[key] = sequence(indent)
                else:
                    out[key] = None
            else:
                out[key] = _value(rest, n)
        return out

    first = lines[0][0]
    val = block(first)
    if pos[0] != len(lines):
        raise YamlError(f"line {lines[pos[0]][2]}: unexpected indentation or content {lines[pos[0]][1]!r}")
    return val


def load(path):
    with open(path, encoding="utf-8") as f:
        return loads(f.read())
