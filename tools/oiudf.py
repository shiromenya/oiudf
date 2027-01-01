#!/usr/bin/env python3
"""Reference parser, validator, and Mozc converter for OIUDF v0.1-draft.

Standard library only (Python 3.10+). Licensed under CC0 1.0 Universal.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STANDARD_DIRECTIVES = {"oiudf", "name", "description", "license", "updated"}
DIRECTIVE_KEY_RE = re.compile(r"^[a-z0-9_-]+$")
FLAG_KEY_RE = re.compile(r"^[a-z0-9_-]+$")

GODAN_ENDING_TO_ROW = {
    "う": "ワ行",
    "く": "カ行",
    "ぐ": "ガ行",
    "す": "サ行",
    "つ": "タ行",
    "ぬ": "ナ行",
    "ぶ": "バ行",
    "む": "マ行",
    "る": "ラ行",
}

GODAN_ROW_TO_ENDING = {v: k for k, v in GODAN_ENDING_TO_ROW.items()}
GODAN_ROW_TO_ENDING["カ行促音便"] = "く"
GODAN_ROW_TO_ENDING["ワ行ウ音便"] = "う"

POS_ALIASES = {
    "人名": "固有名詞:人名",
    "姓": "固有名詞:人名:姓",
    "名": "固有名詞:人名:名",
    "地名": "固有名詞:地名",
    "組織": "固有名詞:組織",
    "名詞サ変": "名詞:サ変",
    "サ変名詞": "名詞:サ変",
    "さ変名詞": "名詞:サ変",
    "名詞形動": "名詞:形動",
    "形容動詞": "名詞:形動",
    "形動": "名詞:形動",
    "形動名詞": "名詞:形動",
    "副詞可能": "名詞:副詞的",
    "単漢字": "名詞:単漢字",
    "動詞ワ行五段": "動詞:五段:ワ行",
    "動詞カ行五段": "動詞:五段:カ行",
    "動詞ガ行五段": "動詞:五段:ガ行",
    "動詞サ行五段": "動詞:五段:サ行",
    "動詞タ行五段": "動詞:五段:タ行",
    "動詞ナ行五段": "動詞:五段:ナ行",
    "動詞バ行五段": "動詞:五段:バ行",
    "動詞マ行五段": "動詞:五段:マ行",
    "動詞ラ行五段": "動詞:五段:ラ行",
    "動詞一段": "動詞:一段",
    "動詞カ変": "動詞:カ変",
    "動詞サ変": "動詞:サ変",
    "接尾一般": "接尾語:一般",
    "接尾人名": "接尾語:人名",
    "接尾地名": "接尾語:地名",
    "助数詞": "接尾語:助数詞",
    "顔文字": "記号:顔文字",
    "慣用句": "短縮よみ",
    "品詞なし": "名詞",
}

MOZC_POS_MAP = {
    "名詞": "名詞",
    "名詞:サ変": "名詞サ変",
    "名詞:形動": "名詞形動",
    "名詞:副詞的": "副詞可能",
    "名詞:単漢字": "単漢字",
    "固有名詞": "固有名詞",
    "固有名詞:人名": "人名",
    "固有名詞:人名:姓": "姓",
    "固有名詞:人名:名": "名",
    "固有名詞:地名": "地名",
    "固有名詞:組織": "組織",
    "動詞:五段:ワ行": "動詞ワ行五段",
    "動詞:五段:ワ行ウ音便": "動詞ワ行五段",
    "動詞:五段:カ行": "動詞カ行五段",
    "動詞:五段:カ行促音便": "動詞カ行五段",
    "動詞:五段:ガ行": "動詞ガ行五段",
    "動詞:五段:サ行": "動詞サ行五段",
    "動詞:五段:タ行": "動詞タ行五段",
    "動詞:五段:ナ行": "動詞ナ行五段",
    "動詞:五段:バ行": "動詞バ行五段",
    "動詞:五段:マ行": "動詞マ行五段",
    "動詞:五段:ラ行": "動詞ラ行五段",
    "動詞:一段": "動詞一段",
    "動詞:サ変": "動詞サ変",
    "動詞:カ変": "動詞カ変",
    "形容詞": "形容詞",
    "副詞": "副詞",
    "連体詞": "連体詞",
    "接続詞": "接続詞",
    "感動詞": "感動詞",
    "接頭語": "接頭語",
    "接尾語": "接尾一般",
    "接尾語:一般": "接尾一般",
    "接尾語:人名": "接尾人名",
    "接尾語:地名": "接尾地名",
    "接尾語:助数詞": "助数詞",
    "記号": "記号",
    "記号:顔文字": "顔文字",
    "記号:絵文字": "記号",
    "短縮よみ": "短縮よみ",
}


@dataclass
class Entry:
    reading: str
    word: str
    pos: str = "名詞"
    comment: str = ""
    flags: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "reading": self.reading,
            "word": self.word,
            "pos": self.pos,
            "comment": self.comment,
            "flags": self.flags,
        }


@dataclass
class WarningMessage:
    line: int
    message: str


@dataclass
class Document:
    directives: dict[str, str] = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)
    warnings: list[WarningMessage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "directives": self.directives,
            "entries": [e.to_dict() for e in self.entries],
            "warning_count": len(self.warnings),
        }


def read_text_auto(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    return raw.decode("utf-8")


def unescape_field(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "t":
                out.append("\t")
                i += 2
            elif nxt == "n":
                out.append("\n")
                i += 2
            elif nxt == "r":
                out.append("\r")
                i += 2
            elif nxt == "\\":
                out.append("\\")
                i += 2
            elif nxt == "#":
                out.append("#")
                i += 2
            else:
                out.append("\\")
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def escape_field(text: str, *, is_reading: bool = False) -> str:
    escaped = (
        text.replace("\\", "\\\\")
        .replace("\t", "\\t")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )
    if is_reading and escaped.startswith("#"):
        escaped = "\\" + escaped
    return escaped


def _normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def _is_blank_non_tab_line(line: str) -> bool:
    if line == "":
        return True
    return all(ch in (" ", "\u3000") for ch in line)


def _parse_flags(raw_flags: str, extra_flags: dict[str, Any]) -> dict[str, Any]:
    flags: dict[str, Any] = dict(extra_flags)
    if raw_flags:
        for token in raw_flags.split(","):
            if not token:
                continue
            if "=" in token:
                key, value = token.split("=", 1)
                if FLAG_KEY_RE.match(key):
                    flags[key] = value
            else:
                if FLAG_KEY_RE.match(token):
                    flags[token] = True

    if flags.get("suppress") is True:
        flags.pop("suggest_only", None)
        flags.pop("priority", None)

    return flags


def _normalize_pos_and_conjugation(
    raw_pos: str,
    reading: str,
    line_no: int,
    warnings: list[WarningMessage],
) -> tuple[str, dict[str, Any]]:
    extra_flags: dict[str, Any] = {}
    pos = raw_pos if raw_pos else "名詞"

    if pos == "抑制単語":
        return "名詞", {"suppress": True}
    if pos == "サジェストのみ":
        return "名詞", {"suggest_only": True}

    pos = POS_ALIASES.get(pos, pos)

    if pos == "動詞:五段":
        if reading and reading[-1] in GODAN_ENDING_TO_ROW:
            pos = f"動詞:五段:{GODAN_ENDING_TO_ROW[reading[-1]]}"
        else:
            warnings.append(
                WarningMessage(
                    line_no,
                    f"動詞:五段 の終止形語尾と reading '{reading}' が整合しないため 名詞 へフォールバックしました",
                )
            )
            return "名詞", extra_flags
    elif pos.startswith("動詞:五段:"):
        row = pos.split(":", 2)[2]
        expected = GODAN_ROW_TO_ENDING.get(row)
        if expected and (not reading or reading[-1] != expected):
            warnings.append(
                WarningMessage(
                    line_no,
                    f"{pos} の終止形語尾 '{expected}' と reading '{reading}' が整合しないため 名詞 へフォールバックしました",
                )
            )
            return "名詞", extra_flags
    elif pos == "動詞:一段":
        if not reading or not reading.endswith("る"):
            warnings.append(
                WarningMessage(
                    line_no,
                    f"動詞:一段 の終止形語尾 'る' と reading '{reading}' が整合しないため 名詞 へフォールバックしました",
                )
            )
            return "名詞", extra_flags
    elif pos == "形容詞":
        if not reading or not reading.endswith("い"):
            warnings.append(
                WarningMessage(
                    line_no,
                    f"形容詞 の終止形語尾 'い' と reading '{reading}' が整合しないため 名詞 へフォールバックしました",
                )
            )
            return "名詞", extra_flags

    return pos, extra_flags


def parse_oiudf(text: str) -> Document:
    # Step 1: Strip leading BOM and split by physical line endings.
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = re.split(r"\r\n|\n|\r", text)

    doc = Document()
    seen_data_row = False
    entry_index: dict[tuple[str, str, str], int] = {}

    for line_no, raw_line in enumerate(lines, start=1):
        # Step 2: Check blank, directive, and comment lines on the raw line.
        if _is_blank_non_tab_line(raw_line):
            continue

        if raw_line.startswith("#@"):
            if not seen_data_row:
                body = raw_line[2:]
                parts = body.split(" ", 1)
                key = parts[0]
                value = parts[1].strip() if len(parts) > 1 else ""
                if DIRECTIVE_KEY_RE.match(key):
                    if key in STANDARD_DIRECTIVES or key.startswith("x-"):
                        doc.directives[key] = _normalize_nfc(value)
            continue

        if raw_line.startswith("#"):
            continue

        seen_data_row = True

        if "\x00" in raw_line:
            doc.warnings.append(
                WarningMessage(line_no, "NUL文字を含むためスキップしました")
            )
            continue

        # Step 3: Split data row by physical tab.
        if "\t" not in raw_line:
            doc.warnings.append(
                WarningMessage(line_no, "タブを含まない不正行のためスキップしました")
            )
            continue

        cols = raw_line.split("\t")
        raw_reading = cols[0]
        raw_word = cols[1] if len(cols) > 1 else ""
        raw_pos = cols[2] if len(cols) > 2 else ""
        raw_comment = cols[3] if len(cols) > 3 else ""
        raw_flags = cols[4] if len(cols) > 4 else ""

        # Step 4: Unescape reading, word, comment and NFC-normalize.
        reading = _normalize_nfc(unescape_field(raw_reading))
        word = _normalize_nfc(unescape_field(raw_word))
        pos_clean = _normalize_nfc(raw_pos)
        comment = _normalize_nfc(unescape_field(raw_comment))
        flags_clean = _normalize_nfc(raw_flags)

        if not reading or not word:
            doc.warnings.append(
                WarningMessage(
                    line_no, "reading または word が空のためスキップしました"
                )
            )
            continue

        pos, extra_flags = _normalize_pos_and_conjugation(
            pos_clean, reading, line_no, doc.warnings
        )
        flags = _parse_flags(flags_clean, extra_flags)

        entry = Entry(
            reading=reading,
            word=word,
            pos=pos,
            comment=comment,
            flags=flags,
        )
        key = (entry.reading, entry.word, entry.pos)
        if key in entry_index:
            doc.entries[entry_index[key]] = entry
        else:
            entry_index[key] = len(doc.entries)
            doc.entries.append(entry)

    return doc


def _format_flags(flags: dict[str, Any]) -> str:
    tokens: list[str] = []
    for key, value in flags.items():
        if value is True:
            tokens.append(key)
        elif value is not False and value is not None:
            tokens.append(f"{key}={value}")
    return ",".join(tokens)


def serialize_oiudf(doc: Document) -> str:
    lines: list[str] = []
    directives = dict(doc.directives)
    directives.setdefault("oiudf", "0.1")

    for key, value in directives.items():
        lines.append(f"#@{key} {value}".rstrip())

    if directives and doc.entries:
        lines.append("")

    for entry in doc.entries:
        cols = [
            escape_field(entry.reading, is_reading=True),
            escape_field(entry.word),
            entry.pos,
            escape_field(entry.comment),
            _format_flags(entry.flags),
        ]
        # Omit trailing empty columns (keep at least reading, word, pos).
        while len(cols) > 3 and cols[-1] == "":
            cols.pop()
        lines.append("\t".join(cols))

    return "\n".join(lines) + ("\n" if lines else "")


def map_pos_to_mozc(pos: str) -> str:
    parts = pos.split(":")
    for length in range(len(parts), 0, -1):
        candidate = ":".join(parts[:length])
        if candidate in MOZC_POS_MAP:
            return MOZC_POS_MAP[candidate]
    return "名詞"


def serialize_mozc(doc: Document) -> str:
    lines: list[str] = []
    for entry in doc.entries:
        if entry.flags.get("suppress") is True:
            mozc_pos = "抑制単語"
        elif entry.flags.get("suggest_only") is True:
            mozc_pos = "サジェストのみ"
        else:
            mozc_pos = map_pos_to_mozc(entry.pos)

        # Mozc TSV does not unescape \n/\t; replace literal tabs/newlines safely.
        reading = entry.reading.replace("\t", " ").replace("\r", "").replace("\n", " ")
        word = entry.word.replace("\t", " ").replace("\r", "").replace("\n", " ")
        comment = entry.comment.replace("\t", " ").replace("\r", "").replace("\n", " ")

        cols = [reading, word, mozc_pos]
        if comment:
            cols.append(comment)
        lines.append("\t".join(cols))

    return "\n".join(lines) + ("\n" if lines else "")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="OIUDF v0.1-draft reference CLI (parse, validate, normalize, to-mozc)"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for cmd in ("parse", "validate", "normalize", "to-mozc"):
        sp = subparsers.add_parser(cmd)
        sp.add_argument("input", type=Path, help="Input OIUDF or Mozc TSV file")
        if cmd in ("normalize", "to-mozc"):
            sp.add_argument("-o", "--output", type=Path, help="Output file path")

    args = parser.parse_args(argv)
    text = read_text_auto(args.input)
    doc = parse_oiudf(text)

    if args.command == "parse":
        print(json.dumps(doc.to_dict(), ensure_ascii=False, indent=2))
        return 0

    if args.command == "validate":
        for w in doc.warnings:
            print(f"[WARN] line {w.line}: {w.message}", file=sys.stderr)
        print(
            f"OK: {len(doc.entries)} entries, {len(doc.warnings)} warnings "
            f"(directives: {len(doc.directives)})"
        )
        return 1 if doc.warnings else 0

    if args.command == "normalize":
        output = serialize_oiudf(doc)
    elif args.command == "to-mozc":
        output = serialize_mozc(doc)
    else:
        return 2

    if args.output:
        args.output.write_text(output, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
