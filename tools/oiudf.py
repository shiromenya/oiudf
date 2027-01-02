#!/usr/bin/env python3
"""Strict canonical parser, validator, and formatter for OIUDF v0.3-draft.

Reads and writes ONLY canonical OIUDF files (requires #@oiudf).
Supports #@oiudf-requires and #@oiudf-recommends version negotiation.
For legacy IME dictionary formats (Mozc, MS-IME, Gboard), use convert.py.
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

SUPPORTED_MAJOR = 0
SUPPORTED_MINOR = 3
PARSER_VERSION = (SUPPORTED_MAJOR, SUPPORTED_MINOR)

CANONICAL_DIRECTIVE_ORDER = (
    "oiudf",
    "oiudf-requires",
    "oiudf-recommends",
    "id",
    "name",
    "version",
    "lang",
    "description",
    "author",
    "url",
    "license",
    "source",
    "updated",
)
STANDARD_DIRECTIVES = set(CANONICAL_DIRECTIVE_ORDER)
VERSION_DIRECTIVES = {"oiudf", "oiudf-requires", "oiudf-recommends"}
MULTI_VALUE_DIRECTIVES = {"source"}

DIRECTIVE_KEY_RE = re.compile(r"^[a-z0-9_-]+$")
VENDOR_KEY_RE = re.compile(r"^x-[a-z0-9]+-[a-z0-9_-]+$")
BCP47_LANGTAG_RE = re.compile(
    r"^(?:"
    r"(?P<lang>[A-Za-z]{2,3}(?:-[A-Za-z]{3}){0,3}|[A-Za-z]{4,8})"
    r"(?:-(?P<script>[A-Za-z]{4}))?"
    r"(?:-(?P<region>[A-Za-z]{2}|[0-9]{3}))?"
    r"(?P<variants>(?:-(?:[A-Za-z0-9]{5,8}|[0-9][A-Za-z0-9]{3}))*)"
    r"(?P<extensions>(?:-[0-9A-WY-Za-wy-z](?:-[A-Za-z0-9]{2,8})+)*)"
    r"(?P<private>(?:-x(?:-[A-Za-z0-9]{1,8})+)?)"
    r")$"
)
VERSION_RE = re.compile(r"^([0-9]+)\.([0-9]+)$")
POS_SYNTAX_RE = re.compile(r"^[a-z0-9-]+(:[a-z0-9-]+)*$")
ASCII_DIGITS_RE = re.compile(r"^[0-9]+$")
ASCII_UPPER_RE = re.compile(r"[A-Z]")

STANDARD_POS_ROOTS = {
    "noun",
    "pronoun",
    "proper",
    "verb",
    "adjective",
    "adverb",
    "prenominal",
    "conjunction",
    "interjection",
    "particle",
    "prefix",
    "suffix",
    "symbol",
    "snippet",
}

STANDARD_POS_SET = {
    "noun",
    "noun:sahen",
    "noun:adjectival",
    "noun:adverbial",
    "noun:number",
    "pronoun",
    "proper",
    "proper:person",
    "proper:person:surname",
    "proper:person:given",
    "proper:place",
    "proper:org",
    "verb",
    "verb:ichidan",
    "verb:godan:wa",
    "verb:godan:wa-uonbin",
    "verb:godan:ka",
    "verb:godan:ka-sokuon",
    "verb:godan:ga",
    "verb:godan:sa",
    "verb:godan:ta",
    "verb:godan:na",
    "verb:godan:ba",
    "verb:godan:ma",
    "verb:godan:ra",
    "verb:sahen",
    "verb:zuru",
    "verb:kahen",
    "adjective",
    "adverb",
    "prenominal",
    "conjunction",
    "interjection",
    "particle",
    "particle:sentence-ending",
    "prefix",
    "prefix:person",
    "prefix:place",
    "prefix:number",
    "suffix",
    "suffix:general",
    "suffix:person",
    "suffix:place",
    "suffix:counter",
    "symbol",
    "symbol:kaomoji",
    "symbol:emoji",
    "symbol:punctuation",
    "snippet",
}

JA_VERB_ENDINGS: dict[str, tuple[str, ...]] = {
    "verb:ichidan": ("る", "ル"),
    "verb:godan:wa": ("う", "ウ"),
    "verb:godan:wa-uonbin": ("う", "ウ"),
    "verb:godan:ka": ("く", "ク"),
    "verb:godan:ka-sokuon": ("く", "ク"),
    "verb:godan:ga": ("ぐ", "グ"),
    "verb:godan:sa": ("す", "ス"),
    "verb:godan:ta": ("つ", "ツ"),
    "verb:godan:na": ("ぬ", "ヌ"),
    "verb:godan:ba": ("ぶ", "ブ"),
    "verb:godan:ma": ("む", "ム"),
    "verb:godan:ra": ("る", "ル"),
    "verb:sahen": ("する", "スル"),
    "verb:zuru": ("ずる", "づる", "ズル", "ヅル"),
    "verb:kahen": ("くる", "クル"),
}


class OiudfFormatError(ValueError):
    """Raised when a file is not a valid OIUDF document (encoding, header, version)."""


class FieldSyntaxError(ValueError):
    """Raised on row-level syntax or validation errors."""


@dataclass
class Entry:
    reading: str
    word: str
    pos: str = "noun"
    flags: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "reading": self.reading,
            "word": self.word,
            "pos": self.pos,
            "flags": self.flags,
        }


@dataclass
class WarningMessage:
    line: int
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {"line": self.line, "message": self.message}


@dataclass
class Document:
    directives: dict[str, Any] = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)
    warnings: list[WarningMessage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "directives": self.directives,
            "entries": [e.to_dict() for e in self.entries],
            "warning_count": len(self.warnings),
        }


def normalize_nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def normalize_bcp47(tag: str) -> str | None:
    """Validate an RFC 5646 / BCP 47 language tag and normalize its casing."""
    m = BCP47_LANGTAG_RE.match(tag)
    if not m:
        return None
    parts = [m.group("lang").lower()]
    if m.group("script"):
        s = m.group("script")
        parts.append(s[0].upper() + s[1:].lower())
    if m.group("region"):
        parts.append(m.group("region").upper())
    if m.group("variants"):
        parts.append(m.group("variants")[1:].lower())
    if m.group("extensions"):
        parts.append(m.group("extensions")[1:].lower())
    if m.group("private"):
        parts.append(m.group("private")[1:].lower())
    return "-".join(parts)


def find_forbidden_char(text: str) -> str | None:
    """Return U+XXXX if text contains forbidden C0/C1 control or Bidi control chars."""
    for ch in text:
        cp = ord(ch)
        if (
            (0x0000 <= cp <= 0x0008)
            or (0x000B <= cp <= 0x000C)
            or (0x000E <= cp <= 0x001F)
            or (0x007F <= cp <= 0x009F)
            or (0x202A <= cp <= 0x202E)
            or (0x2066 <= cp <= 0x2069)
        ):
            return f"U+{cp:04X}"
    return None


def decode_utf8_strict(raw: bytes) -> str:
    """Decode strict UTF-8 bytes and strip an optional leading UTF-8 BOM."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise OiudfFormatError(f"Invalid UTF-8 byte sequence: {exc}") from exc
    if text.startswith("\ufeff"):
        text = text[1:]
    return text


def read_oiudf_file(path: Path) -> Document:
    return parse_oiudf_bytes(path.read_bytes())


def parse_oiudf_bytes(raw: bytes) -> Document:
    return parse_oiudf(decode_utf8_strict(raw))


def unescape_field(text: str) -> str:
    """Strictly unescape reading or word columns."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            if i + 1 >= n:
                raise FieldSyntaxError("列末尾にエスケープされていない単独の '\\' があります")
            nxt = text[i + 1]
            if nxt == "t":
                out.append("\t")
            elif nxt == "n":
                out.append("\n")
            elif nxt == "r":
                out.append("\r")
            elif nxt == "\\":
                out.append("\\")
            elif nxt == "#":
                out.append("#")
            else:
                raise FieldSyntaxError(f"未定義のエスケープシーケンス '\\{nxt}' です")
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


def split_unescaped_commas(raw_flags: str) -> list[str]:
    tokens: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(raw_flags)
    while i < n:
        ch = raw_flags[i]
        if ch == "\\":
            if i + 1 >= n:
                buf.append(ch)
                i += 1
            else:
                buf.append(ch)
                buf.append(raw_flags[i + 1])
                i += 2
        elif ch == ",":
            tokens.append("".join(buf))
            buf = []
            i += 1
        else:
            buf.append(ch)
            i += 1
    tokens.append("".join(buf))
    return tokens


def unescape_flag_value(raw_val: str) -> str:
    out: list[str] = []
    i = 0
    n = len(raw_val)
    while i < n:
        ch = raw_val[i]
        if ch == "\\":
            if i + 1 >= n:
                raise FieldSyntaxError("フラグ値の末尾に単独の '\\' があります")
            nxt = raw_val[i + 1]
            if nxt == ",":
                out.append(",")
            elif nxt == "\\":
                out.append("\\")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "n":
                out.append("\n")
            elif nxt == "r":
                out.append("\r")
            else:
                raise FieldSyntaxError(f"フラグ値内の未定義エスケープ '\\{nxt}' です")
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def escape_flag_value(val: str) -> str:
    return (
        val.replace("\\", "\\\\")
        .replace(",", "\\,")
        .replace("\t", "\\t")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
    )


def _is_blank_line(line: str) -> bool:
    return line == "" or all(ch in (" ", "\u3000") for ch in line)


def _parse_version_tuple(raw_value: str, key: str, line_no: int) -> tuple[int, int]:
    core = raw_value.split("-", 1)[0]
    m = VERSION_RE.match(core)
    if not m:
        raise OiudfFormatError(f"Invalid #@{key} version syntax at line {line_no}: '{raw_value}'")
    return int(m.group(1)), int(m.group(2))


def _finalize_header(
    raw_directives: list[tuple[int, str, str]],
    doc: Document,
) -> bool:
    """Validate header directives and return True if forward-compat mode is active.

    Forward-compat mode is active when requires <= PARSER_VERSION < recommends.
    """
    ver_tuples: dict[str, tuple[int, int]] = {}
    for line_no, key, value in raw_directives:
        if key in VERSION_DIRECTIVES:
            vt = _parse_version_tuple(value, key, line_no)
            if key in ver_tuples:
                doc.warnings.append(
                    WarningMessage(line_no, f"重複した #@{key} ディレクティブを上書きしました")
                )
            ver_tuples[key] = vt
            doc.directives[key] = f"{vt[0]}.{vt[1]}"

    if "oiudf" not in ver_tuples:
        raise OiudfFormatError("Missing required #@oiudf header directive")

    oiudf_ver = ver_tuples["oiudf"]
    req_ver = ver_tuples.get(
        "oiudf-requires",
        oiudf_ver if oiudf_ver[0] == 0 else (oiudf_ver[0], 0),
    )
    rec_ver = ver_tuples.get("oiudf-recommends", oiudf_ver)

    if req_ver[0] != oiudf_ver[0] or rec_ver[0] != oiudf_ver[0]:
        raise OiudfFormatError(
            f"Major version mismatch among #@oiudf ({oiudf_ver}), "
            f"#@oiudf-requires ({req_ver}), #@oiudf-recommends ({rec_ver})"
        )
    if not (req_ver <= rec_ver <= oiudf_ver):
        raise OiudfFormatError(
            f"Invalid version ordering: requires {req_ver} <= recommends {rec_ver} <= oiudf {oiudf_ver} must hold"
        )
    if PARSER_VERSION[0] != req_ver[0] or PARSER_VERSION < req_ver:
        raise OiudfFormatError(
            f"Unsupported OIUDF version: file requires {req_ver[0]}.{req_ver[1]}, "
            f"parser supports {SUPPORTED_MAJOR}.{SUPPORTED_MINOR}"
        )
    if oiudf_ver[0] == 0 and oiudf_ver < PARSER_VERSION:
        raise OiudfFormatError(
            f"Incompatible older draft version {oiudf_ver[0]}.{oiudf_ver[1]} "
            f"(parser supports {SUPPORTED_MAJOR}.{SUPPORTED_MINOR})"
        )

    forward_compat = PARSER_VERSION < rec_ver

    for line_no, key, value in raw_directives:
        bad = find_forbidden_char(value)
        if bad is not None:
            raise OiudfFormatError(
                f"Forbidden control/bidi character {bad} in directive '#@{key}' at line {line_no}"
            )
        if key in VERSION_DIRECTIVES:
            continue
        if not DIRECTIVE_KEY_RE.match(key):
            raise OiudfFormatError(f"Invalid directive key syntax at line {line_no}: '#@{key}'")

        if key in MULTI_VALUE_DIRECTIVES:
            if not value:
                doc.warnings.append(
                    WarningMessage(line_no, f"空の #@{key} ディレクティブを無視しました")
                )
                continue
            doc.directives.setdefault(key, []).append(value)
        elif key in STANDARD_DIRECTIVES:
            if key == "lang":
                canon_lang = normalize_bcp47(value)
                if canon_lang is None:
                    raise OiudfFormatError(
                        f"Invalid #@lang BCP 47 tag at line {line_no}: '{value}'"
                    )
                value = canon_lang
            if key in doc.directives:
                doc.warnings.append(
                    WarningMessage(line_no, f"重複した #@{key} ディレクティブを上書きしました")
                )
            doc.directives[key] = value
        elif key.startswith("x-"):
            if not VENDOR_KEY_RE.match(key):
                raise OiudfFormatError(
                    f"Invalid vendor directive key at line {line_no}: '#@{key}'"
                )
            if key in doc.directives:
                doc.warnings.append(
                    WarningMessage(line_no, f"重複した #@{key} ディレクティブを上書きしました")
                )
            doc.directives[key] = value
        else:
            if forward_compat:
                doc.warnings.append(
                    WarningMessage(
                        line_no, f"未知のディレクティブ '#@{key}' を互換モードで無視しました"
                    )
                )
            else:
                raise OiudfFormatError(
                    f"Unknown standard directive '#@{key}' at line {line_no} "
                    f"(parser {SUPPORTED_MAJOR}.{SUPPORTED_MINOR} >= recommends {rec_ver[0]}.{rec_ver[1]})"
                )

    return forward_compat


def _validate_pos(
    pos: str,
    reading: str,
    line_no: int,
    warnings: list[WarningMessage],
    *,
    forward_compat: bool,
) -> str:
    if not POS_SYNTAX_RE.match(pos):
        raise FieldSyntaxError(f"不正な品詞識別子構文です: '{pos}'")
    root = pos.split(":", 1)[0]
    if root not in STANDARD_POS_ROOTS:
        raise FieldSyntaxError(f"未知のルート品詞です: '{pos}'")
    if pos == "verb:godan":
        raise FieldSyntaxError("'verb:godan' には第3階層の活用行（例: verb:godan:ra）が必須です")
    if pos not in STANDARD_POS_SET:
        if forward_compat:
            warnings.append(
                WarningMessage(line_no, f"未知の細分類品詞 '{pos}' を互換モードで保持します")
            )
        else:
            raise FieldSyntaxError(f"標準一覧にない細分類品詞です: '{pos}'")
    if pos in JA_VERB_ENDINGS:
        expected_endings = JA_VERB_ENDINGS[pos]
        if not reading or not reading.endswith(expected_endings):
            raise FieldSyntaxError(
                f"品詞 '{pos}' の終止形語尾 {expected_endings} と reading '{reading}' が一致しません"
            )
    return pos


def _parse_flags(
    raw_flags: str,
    line_no: int,
    warnings: list[WarningMessage],
    *,
    forward_compat: bool,
) -> dict[str, Any]:
    if raw_flags == "":
        return {}

    tokens = split_unescaped_commas(raw_flags)
    flags: dict[str, Any] = {}
    seen_keys: set[str] = set()

    for token in tokens:
        if token == "":
            raise FieldSyntaxError("flags 列に空要素（連続または末尾のカンマ）があります")

        if "=" in token:
            key, raw_val = token.split("=", 1)
            has_eq = True
        else:
            key, raw_val = token, ""
            has_eq = False

        if not DIRECTIVE_KEY_RE.match(key):
            raise FieldSyntaxError(f"不正なフラグキー構文です: '{key}'")

        is_standard = key in {
            "suppress",
            "suggest_only",
            "standalone_only",
            "typo_correction",
            "cost",
            "lang",
            "word_lang",
            "tag",
            "annotation",
            "description",
        }
        is_vendor = bool(VENDOR_KEY_RE.match(key))
        if not is_standard and not is_vendor:
            if not key.startswith("x-") and forward_compat:
                warnings.append(
                    WarningMessage(line_no, f"未知のフラグ '{key}' を互換モードで無視しました")
                )
                continue
            raise FieldSyntaxError(f"未知または不正なフラグキーです: '{key}'")

        val = unescape_flag_value(raw_val) if has_eq else ""
        bad_flag_ch = find_forbidden_char(val)
        if bad_flag_ch is not None:
            raise FieldSyntaxError(f"フラグ値に禁止された制御/双方向文字 ({bad_flag_ch}) が含まれています")

        if key != "tag" and key in seen_keys:
            warnings.append(
                WarningMessage(line_no, f"同一行内で重複したフラグ '{key}' を後勝ちで上書きしました")
            )
        seen_keys.add(key)

        if key in {"suppress", "suggest_only", "standalone_only", "typo_correction"}:
            if not has_eq or val == "true":
                flags[key] = True
            elif val == "false":
                flags.pop(key, None)
            else:
                raise FieldSyntaxError(f"真偽値フラグ '{key}' の値が不正です: '{val}'")
        elif key == "cost":
            if not has_eq or not ASCII_DIGITS_RE.match(val):
                raise FieldSyntaxError(f"cost フラグには 0..10000 の整数が必要です: '{token}'")
            cost_val = int(val)
            if not (0 <= cost_val <= 10000):
                raise FieldSyntaxError(f"cost フラグが範囲外（0..10000）です: {cost_val}")
            flags["cost"] = cost_val
        elif key == "lang":
            if not has_eq:
                raise FieldSyntaxError("lang フラグには BCP 47 言語タグまたは '*' が必要です")
            if val == "*":
                flags["lang"] = "*"
            else:
                canon = normalize_bcp47(val)
                if canon is None:
                    raise FieldSyntaxError(f"lang フラグの BCP 47 言語タグが不正です: '{val}'")
                flags["lang"] = canon
        elif key == "word_lang":
            if not has_eq:
                raise FieldSyntaxError("word_lang フラグには BCP 47 言語タグが必要です")
            canon = normalize_bcp47(val)
            if canon is None:
                raise FieldSyntaxError(f"word_lang フラグの BCP 47 言語タグが不正です: '{val}'")
            flags["word_lang"] = canon
        elif key == "tag":
            if not has_eq or val == "":
                raise FieldSyntaxError("tag フラグには非空の値が必要です")
            tags = set(flags.get("tag", []))
            tags.add(val)
            flags["tag"] = sorted(tags)
        elif key in {"annotation", "description"}:
            if not has_eq or val == "":
                raise FieldSyntaxError(f"{key} フラグには非空の文字列値が必要です")
            flags[key] = val
        else:
            flags[key] = val if has_eq else True

    return flags


def parse_oiudf(text: str) -> Document:
    """Parse an already UTF-8 decoded OIUDF string."""
    if text.startswith("\ufeff"):
        text = text[1:]

    lines = re.split(r"\r\n|\n", text)
    if lines and lines[-1] == "":
        lines.pop()

    doc = Document()
    raw_directives: list[tuple[int, str, str]] = []
    header_finalized = False
    forward_compat = False
    entry_index: dict[tuple[str, str, str, str, str], int] = {}

    for line_no, raw_line in enumerate(lines, start=1):
        if "\r" in raw_line:
            doc.warnings.append(
                WarningMessage(line_no, "単独の CR (\\r) を含む不正行のためスキップしました")
            )
            continue

        if _is_blank_line(raw_line):
            continue

        if raw_line.startswith("#@"):
            if not header_finalized:
                body = raw_line[2:]
                parts = body.split(" ", 1)
                key = parts[0]
                value = parts[1].strip(" ") if len(parts) > 1 else ""
                raw_directives.append((line_no, key, value))
            continue

        if raw_line.startswith("#"):
            continue

        if not header_finalized:
            header_finalized = True
            forward_compat = _finalize_header(raw_directives, doc)

        bad_raw = find_forbidden_char(raw_line)
        if bad_raw is not None:
            doc.warnings.append(
                WarningMessage(
                    line_no, f"禁止された制御/双方向文字 ({bad_raw}) を含むためスキップしました"
                )
            )
            continue

        cols = raw_line.split("\t")
        if len(cols) < 2:
            doc.warnings.append(
                WarningMessage(line_no, "列数が2未満（タブなし）のためスキップしました")
            )
            continue
        if len(cols) > 4:
            doc.warnings.append(
                WarningMessage(line_no, f"列数が上限4を超えています（{len(cols)}列）")
            )
            continue

        try:
            reading = normalize_nfc(unescape_field(cols[0]))
            word = unescape_field(cols[1])
            raw_pos = cols[2] if len(cols) > 2 and cols[2] != "" else "noun"
            raw_flags = cols[3] if len(cols) > 3 else ""

            if not reading or not word:
                raise FieldSyntaxError("reading または word が空文字列です")

            if ASCII_UPPER_RE.search(reading):
                raise FieldSyntaxError(
                    f"reading に ASCII 大文字 (A-Z) は使用できません: '{reading}'"
                )

            for field_val in (reading, word):
                bad_ch = find_forbidden_char(field_val)
                if bad_ch is not None:
                    raise FieldSyntaxError(
                        f"禁止された制御/双方向文字 ({bad_ch}) が含まれています"
                    )

            pos = _validate_pos(
                raw_pos, reading, line_no, doc.warnings, forward_compat=forward_compat
            )
            flags = _parse_flags(
                raw_flags, line_no, doc.warnings, forward_compat=forward_compat
            )
        except FieldSyntaxError as exc:
            doc.warnings.append(WarningMessage(line_no, str(exc)))
            continue

        entry = Entry(reading=reading, word=word, pos=pos, flags=flags)
        default_lang = doc.directives.get("lang", "*")
        effective_lang = str(entry.flags.get("lang", default_lang))
        word_lang = str(entry.flags.get("word_lang", ""))
        dedup_key = (entry.reading, entry.word, entry.pos, effective_lang, word_lang)
        if dedup_key in entry_index:
            doc.warnings.append(
                WarningMessage(
                    line_no,
                    f"重複エントリ ({entry.reading}, {entry.word}, {entry.pos}, {effective_lang}, {word_lang}) を後勝ちで上書きしました",
                )
            )
            prev = doc.entries[entry_index[dedup_key]]
            merged_tags = sorted(set(prev.flags.get("tag", [])) | set(entry.flags.get("tag", [])))
            if merged_tags:
                entry.flags["tag"] = merged_tags
            doc.entries[entry_index[dedup_key]] = entry
        else:
            entry_index[dedup_key] = len(doc.entries)
            doc.entries.append(entry)

    if not header_finalized:
        _finalize_header(raw_directives, doc)

    return doc


def format_flags_canonical(flags: dict[str, Any]) -> str:
    tokens: list[str] = []
    if flags.get("suppress") is True:
        tokens.append("suppress")
    if flags.get("suggest_only") is True:
        tokens.append("suggest_only")
    if flags.get("standalone_only") is True:
        tokens.append("standalone_only")
    if flags.get("typo_correction") is True:
        tokens.append("typo_correction")
    if "cost" in flags:
        tokens.append(f"cost={flags['cost']}")
    if "lang" in flags:
        tokens.append(f"lang={escape_flag_value(str(flags['lang']))}")
    if "word_lang" in flags:
        tokens.append(f"word_lang={escape_flag_value(str(flags['word_lang']))}")
    if "tag" in flags:
        for t in sorted(set(flags["tag"])):
            tokens.append(f"tag={escape_flag_value(str(t))}")
    if "annotation" in flags:
        tokens.append(f"annotation={escape_flag_value(str(flags['annotation']))}")
    if "description" in flags:
        tokens.append(f"description={escape_flag_value(str(flags['description']))}")

    vendor_keys = sorted(k for k in flags if k.startswith("x-"))
    for k in vendor_keys:
        v = flags[k]
        if v is True:
            tokens.append(k)
        elif isinstance(v, str):
            tokens.append(f"{k}={escape_flag_value(v)}")
    return ",".join(tokens)


def serialize_oiudf(doc: Document) -> str:
    """Serialize a Document into deterministic Canonical OIUDF v0.3 form."""
    lines: list[str] = []
    directives = dict(doc.directives)
    directives.setdefault("oiudf", f"{SUPPORTED_MAJOR}.{SUPPORTED_MINOR}")

    for key in CANONICAL_DIRECTIVE_ORDER:
        if key in directives:
            val = directives[key]
            if key in MULTI_VALUE_DIRECTIVES and isinstance(val, list):
                for item in val:
                    lines.append(f"#@{key} {item}" if item != "" else f"#@{key}")
                continue
            if key in VERSION_DIRECTIVES:
                val = val.split("-", 1)[0]
            lines.append(f"#@{key} {val}" if val != "" else f"#@{key}")

    for key in sorted(k for k in directives if k.startswith("x-")):
        val = directives[key]
        lines.append(f"#@{key} {val}" if val != "" else f"#@{key}")

    if lines and doc.entries:
        lines.append("")

    for entry in doc.entries:
        r_esc = escape_field(entry.reading, is_reading=True)
        w_esc = escape_field(entry.word)
        f_esc = format_flags_canonical(entry.flags)

        if f_esc:
            lines.append(f"{r_esc}\t{w_esc}\t{entry.pos}\t{f_esc}")
        else:
            lines.append(f"{r_esc}\t{w_esc}\t{entry.pos}")

    return "\n".join(lines) + "\n"


def resolve_pos_with_fallback(pos: str, target_map: dict[str, str], default_pos: str) -> tuple[str, bool]:
    """Resolve an OIUDF POS against a target IME mapping table.

    Returns (mapped_pos, is_exact_match).
    Order: 1. Exact match -> 2. Strip ':segment' from right -> 3. default_pos.
    """
    if pos in target_map:
        return target_map[pos], True
    parts = pos.split(":")
    for length in range(len(parts) - 1, 0, -1):
        candidate = ":".join(parts[:length])
        if candidate in target_map:
            return target_map[candidate], False
    return default_pos, False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="OIUDF v0.3-draft canonical CLI (parse, validate, format)"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for cmd in ("parse", "validate", "format"):
        sp = subparsers.add_parser(cmd)
        sp.add_argument("input", type=Path, help="Input canonical OIUDF file")
        if cmd == "format":
            sp.add_argument("-o", "--output", type=Path, help="Output file path")

    args = parser.parse_args(argv)
    try:
        doc = read_oiudf_file(args.input)
    except OiudfFormatError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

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

    if args.command == "format":
        output = serialize_oiudf(doc)
        if args.output:
            args.output.write_bytes(output.encode("utf-8"))
        else:
            sys.stdout.write(output)
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
