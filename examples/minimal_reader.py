#!/usr/bin/env python3
"""Minimal OIUDF v0.2 reader example (~85 lines, standard library only).

Demonstrates the minimum code an IME needs to read canonical OIUDF files.
For full strict validation and formatting, see tools/oiudf.py.
Licensed under CC0 1.0 Universal.
"""

from __future__ import annotations

import sys
import unicodedata
from pathlib import Path
from typing import Iterator

ESCAPES = {"t": "\t", "n": "\n", "r": "\r", "\\": "\\", "#": "#"}


def unescape(s: str) -> str:
    out, i, n = [], 0, len(s)
    while i < n:
        if s[i] == "\\":
            if i + 1 >= n or s[i + 1] not in ESCAPES:
                raise ValueError(f"invalid escape in {s!r}")
            out.append(ESCAPES[s[i + 1]])
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def read_oiudf(path: Path) -> tuple[dict[str, object], Iterator[dict[str, object]]]:
    text = path.read_bytes().decode("utf-8").lstrip("\ufeff")
    lines = text.splitlines()

    directives: dict[str, object] = {}
    data_start = 0
    for idx, line in enumerate(lines):
        if not line or line.strip(" \u3000") == "":
            continue
        if line.startswith("#@"):
            key, _, val = line[2:].partition(" ")
            val = val.strip(" ")
            if key == "source":
                directives.setdefault("source", []).append(val)
            else:
                directives[key] = val.split("-", 1)[0] if key.startswith("oiudf") else val
            continue
        if line.startswith("#"):
            continue
        data_start = idx
        break
    else:
        data_start = len(lines)

    if directives.get("oiudf") != "0.2":
        raise ValueError(f"Expected #@oiudf 0.2, got {directives.get('oiudf')!r}")

    def _entries() -> Iterator[dict[str, object]]:
        for line in lines[data_start:]:
            if not line or line.strip(" \u3000") == "" or line.startswith("#"):
                continue
            cols = line.split("\t")
            if not (2 <= len(cols) <= 5):
                continue
            reading = unicodedata.normalize("NFC", unescape(cols[0]))
            word = unescape(cols[1])
            pos = cols[2] if len(cols) > 2 and cols[2] else "noun"
            comment = unescape(cols[3]) if len(cols) > 3 else ""
            raw_flags = cols[4] if len(cols) > 4 else ""
            if not reading or not word:
                continue
            yield {
                "reading": reading,
                "word": word,
                "pos": pos,
                "comment": comment,
                "raw_flags": raw_flags,
            }

    return directives, _entries()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"Usage: {sys.argv[0]} <file.oiudf.tsv>")
    directives, entries_iter = read_oiudf(Path(sys.argv[1]))
    entries = list(entries_iter)
    print(f"OIUDF {directives['oiudf']}: {len(entries)} entries (lang={directives.get('lang', '*')})")
    for e in entries[:5]:
        print(f"  {e['reading']} -> {e['word']} [{e['pos']}]")
