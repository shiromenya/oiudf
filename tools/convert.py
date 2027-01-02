#!/usr/bin/env python3
"""Explicit converters between OIUDF v0.3-draft and Mozc, MS-IME, and Gboard.

Implements CONVERTERS.md (encoding conversion, complete POS tables, lossy handling).
Standard library only (Python 3.10+). Licensed under CC0 1.0 Universal.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from oiudf import (
    ASCII_UPPER_RE,
    JA_VERB_ENDINGS,
    Document,
    Entry,
    OiudfFormatError,
    WarningMessage,
    find_forbidden_char,
    normalize_bcp47,
    normalize_nfc,
    read_oiudf_file,
    resolve_pos_with_fallback,
    serialize_oiudf,
)

GBOARD_HEADER_RE = re.compile(r"^#\s*Gboard Dictionary version:(\d+)\s*$")


class ConversionAbortedError(ValueError):
    """Raised in --on-lossy strict mode when conversion loses information."""


# ---------------------------------------------------------------------------
# Mozc / Google Japanese Input tables (src/protocol/user_dictionary_storage.proto)
# ---------------------------------------------------------------------------
MOZC_TO_OIUDF: dict[str, tuple[str, dict[str, Any], bool]] = {
    "名詞": ("noun", {}, True),
    "短縮よみ": ("snippet", {}, True),
    "サジェストのみ": ("noun", {"suggest_only": True}, True),
    "候補のみ": ("noun", {"suggest_only": True}, False),
    "抑制単語": ("noun", {"suppress": True}, True),
    "固有名詞": ("proper", {}, True),
    "人名": ("proper:person", {}, True),
    "姓": ("proper:person:surname", {}, True),
    "名": ("proper:person:given", {}, True),
    "組織": ("proper:org", {}, True),
    "地名": ("proper:place", {}, True),
    "名詞サ変": ("noun:sahen", {}, True),
    "名詞形動": ("noun:adjectival", {}, True),
    "数": ("noun:number", {}, True),
    "アルファベット": ("noun", {}, False),
    "記号": ("symbol", {}, True),
    "顔文字": ("symbol:kaomoji", {}, True),
    "副詞": ("adverb", {}, True),
    "連体詞": ("prenominal", {}, True),
    "接続詞": ("conjunction", {}, True),
    "感動詞": ("interjection", {}, True),
    "接頭語": ("prefix", {}, True),
    "助数詞": ("suffix:counter", {}, True),
    "接尾一般": ("suffix:general", {}, True),
    "接尾人名": ("suffix:person", {}, True),
    "接尾地名": ("suffix:place", {}, True),
    "動詞ワ行五段": ("verb:godan:wa", {}, True),
    "動詞カ行五段": ("verb:godan:ka", {}, True),
    "動詞サ行五段": ("verb:godan:sa", {}, True),
    "動詞タ行五段": ("verb:godan:ta", {}, True),
    "動詞ナ行五段": ("verb:godan:na", {}, True),
    "動詞マ行五段": ("verb:godan:ma", {}, True),
    "動詞ラ行五段": ("verb:godan:ra", {}, True),
    "動詞ガ行五段": ("verb:godan:ga", {}, True),
    "動詞バ行五段": ("verb:godan:ba", {}, True),
    "動詞ハ行四段": ("verb", {}, False),
    "動詞一段": ("verb:ichidan", {}, True),
    "動詞カ変": ("verb:kahen", {}, True),
    "動詞サ変": ("verb:sahen", {}, True),
    "動詞ザ変": ("verb:zuru", {}, True),
    "動詞ラ変": ("verb", {}, False),
    "形容詞": ("adjective", {}, True),
    "終助詞": ("particle:sentence-ending", {}, True),
    "句読点": ("symbol:punctuation", {}, True),
    "独立語": ("interjection", {}, False),
    "品詞なし": ("noun", {}, False),
    "副詞可能": ("noun:adverbial", {}, False),
    "単漢字": ("noun", {"standalone_only": True}, False),
}

OIUDF_TO_MOZC: dict[str, str] = {
    "noun": "名詞",
    "noun:sahen": "名詞サ変",
    "noun:adjectival": "名詞形動",
    "noun:number": "数",
    "proper": "固有名詞",
    "proper:person": "人名",
    "proper:person:surname": "姓",
    "proper:person:given": "名",
    "proper:org": "組織",
    "proper:place": "地名",
    "verb:godan:wa": "動詞ワ行五段",
    "verb:godan:ka": "動詞カ行五段",
    "verb:godan:sa": "動詞サ行五段",
    "verb:godan:ta": "動詞タ行五段",
    "verb:godan:na": "動詞ナ行五段",
    "verb:godan:ma": "動詞マ行五段",
    "verb:godan:ra": "動詞ラ行五段",
    "verb:godan:ga": "動詞ガ行五段",
    "verb:godan:ba": "動詞バ行五段",
    "verb:ichidan": "動詞一段",
    "verb:kahen": "動詞カ変",
    "verb:sahen": "動詞サ変",
    "verb:zuru": "動詞ザ変",
    "adjective": "形容詞",
    "adverb": "副詞",
    "prenominal": "連体詞",
    "conjunction": "接続詞",
    "interjection": "感動詞",
    "particle:sentence-ending": "終助詞",
    "prefix": "接頭語",
    "suffix": "接尾一般",
    "suffix:general": "接尾一般",
    "suffix:person": "接尾人名",
    "suffix:place": "接尾地名",
    "suffix:counter": "助数詞",
    "symbol": "記号",
    "symbol:kaomoji": "顔文字",
    "symbol:punctuation": "句読点",
    "snippet": "短縮よみ",
}
OIUDF_TO_MOZC_APPROX: dict[str, str] = {
    "verb:godan:wa-uonbin": "動詞ワ行五段",
    "verb:godan:ka-sokuon": "動詞カ行五段",
}

# ---------------------------------------------------------------------------
# Microsoft IME tables (MS-IME Dictionary Tool + Mozc third_party_pos_map.def)
# ---------------------------------------------------------------------------
MSIME_TO_OIUDF: dict[str, tuple[str, dict[str, Any], bool]] = {
    "名詞": ("noun", {}, True),
    "名詞非接尾": ("noun", {}, False),
    "さ変名詞": ("noun:sahen", {}, True),
    "サ変名詞": ("noun:sahen", {}, False),
    "さ変名詞非接尾": ("noun:sahen", {}, False),
    "ざ変名詞": ("noun:sahen", {}, False),
    "ざ変名詞非接尾": ("noun:sahen", {}, False),
    "形動名詞": ("noun:adjectival", {}, True),
    "形容動詞": ("noun:adjectival", {}, False),
    "形動名詞非接尾": ("noun:adjectival", {}, False),
    "さ変形動名詞": ("noun:sahen", {}, False),
    "副詞的名詞": ("noun:adverbial", {}, True),
    "代名詞": ("pronoun", {}, True),
    "数詞": ("noun:number", {}, True),
    "冠数詞": ("prefix:number", {}, True),
    "単漢字": ("noun", {"standalone_only": True}, True),
    "固有名詞": ("proper", {}, True),
    "その他固有名詞": ("proper", {}, False),
    "その他の固有名詞": ("proper", {}, False),
    "人名": ("proper:person", {}, True),
    "姓": ("proper:person:surname", {}, True),
    "名": ("proper:person:given", {}, True),
    "地名": ("proper:place", {}, True),
    "地名その他": ("proper:place", {}, False),
    "組織": ("proper:org", {}, True),
    "会社・団体": ("proper:org", {}, False),
    "あわ行五段": ("verb:godan:wa", {}, True),
    "ワ行五段": ("verb:godan:wa", {}, False),
    "か行五段": ("verb:godan:ka", {}, True),
    "カ行五段": ("verb:godan:ka", {}, False),
    "が行五段": ("verb:godan:ga", {}, True),
    "ガ行五段": ("verb:godan:ga", {}, False),
    "さ行五段": ("verb:godan:sa", {}, True),
    "サ行五段": ("verb:godan:sa", {}, False),
    "た行五段": ("verb:godan:ta", {}, True),
    "タ行五段": ("verb:godan:ta", {}, False),
    "な行五段": ("verb:godan:na", {}, True),
    "ナ行五段": ("verb:godan:na", {}, False),
    "ば行五段": ("verb:godan:ba", {}, True),
    "バ行五段": ("verb:godan:ba", {}, False),
    "ま行五段": ("verb:godan:ma", {}, True),
    "マ行五段": ("verb:godan:ma", {}, False),
    "ら行五段": ("verb:godan:ra", {}, True),
    "ラ行五段": ("verb:godan:ra", {}, False),
    "一段動詞": ("verb:ichidan", {}, True),
    "カ変動詞": ("verb:kahen", {}, True),
    "か変動詞": ("verb:kahen", {}, False),
    "サ変動詞": ("verb:sahen", {}, True),
    "さ変動詞": ("verb:sahen", {}, False),
    "ザ変動詞": ("verb:zuru", {}, True),
    "ざ変動詞": ("verb:zuru", {}, False),
    "五段動詞": ("verb", {}, False),
    "形容詞": ("adjective", {}, True),
    "形容詞ガル": ("adjective", {}, False),
    "形容詞ュウ": ("adjective", {}, False),
    "形容動詞タル": ("noun:adjectival", {}, False),
    "形容動詞ノ": ("noun:adjectival", {}, False),
    "副詞": ("adverb", {}, True),
    "さ変副詞": ("adverb", {}, False),
    "連体詞": ("prenominal", {}, True),
    "接続詞": ("conjunction", {}, True),
    "感動詞": ("interjection", {}, True),
    "独立語": ("interjection", {}, False),
    "その他自立語": ("noun", {}, False),
    "終助詞": ("particle:sentence-ending", {}, True),
    "接頭語": ("prefix", {}, True),
    "姓名接頭語": ("prefix:person", {}, True),
    "地名接頭語": ("prefix:place", {}, True),
    "接尾語": ("suffix:general", {}, True),
    "丁寧接尾語": ("suffix:general", {}, False),
    "姓名接尾語": ("suffix:person", {}, True),
    "地名接尾語": ("suffix:place", {}, True),
    "助数詞": ("suffix:counter", {}, True),
    "記号": ("symbol", {}, True),
    "顔文字": ("symbol:kaomoji", {}, True),
    "短縮よみ": ("snippet", {}, True),
    "慣用句": ("snippet", {}, False),
    "抑制単語": ("noun", {"suppress": True}, True),
}

OIUDF_TO_MSIME: dict[str, str] = {
    "noun": "名詞",
    "noun:sahen": "さ変名詞",
    "noun:adjectival": "形動名詞",
    "noun:adverbial": "副詞的名詞",
    "noun:number": "数詞",
    "pronoun": "代名詞",
    "proper": "固有名詞",
    "proper:person": "人名",
    "proper:person:surname": "姓",
    "proper:person:given": "名",
    "proper:place": "地名",
    "proper:org": "組織",
    "verb:godan:wa": "あわ行五段",
    "verb:godan:ka": "か行五段",
    "verb:godan:ga": "が行五段",
    "verb:godan:sa": "さ行五段",
    "verb:godan:ta": "た行五段",
    "verb:godan:na": "な行五段",
    "verb:godan:ba": "ば行五段",
    "verb:godan:ma": "ま行五段",
    "verb:godan:ra": "ら行五段",
    "verb:ichidan": "一段動詞",
    "verb:kahen": "カ変動詞",
    "verb:sahen": "サ変動詞",
    "verb:zuru": "ザ変動詞",
    "adjective": "形容詞",
    "adverb": "副詞",
    "prenominal": "連体詞",
    "conjunction": "接続詞",
    "interjection": "感動詞",
    "particle:sentence-ending": "終助詞",
    "prefix": "接頭語",
    "prefix:person": "姓名接頭語",
    "prefix:place": "地名接頭語",
    "prefix:number": "冠数詞",
    "suffix": "接尾語",
    "suffix:general": "接尾語",
    "suffix:person": "姓名接尾語",
    "suffix:place": "地名接尾語",
    "suffix:counter": "助数詞",
    "symbol": "記号",
    "symbol:kaomoji": "顔文字",
    "snippet": "短縮よみ",
}
OIUDF_TO_MSIME_APPROX: dict[str, str] = {
    "verb:godan:wa-uonbin": "あわ行五段",
    "verb:godan:ka-sokuon": "か行五段",
}

# ---------------------------------------------------------------------------
# Gboard tables
# ---------------------------------------------------------------------------
GBOARD_TO_OIUDF: dict[str, tuple[str, bool]] = {
    "": ("noun", True),
    "名詞": ("noun", True),
    "人名": ("proper:person", True),
    "姓": ("proper:person:surname", True),
    "名": ("proper:person:given", True),
    "地名": ("proper:place", True),
    "団体": ("proper:org", True),
    "組織": ("proper:org", False),
    "固有名詞": ("proper", True),
    "動詞": ("verb", True),
    "形容詞": ("adjective", True),
    "形容動詞": ("noun:adjectival", True),
    "サ変名詞": ("noun:sahen", True),
    "副詞": ("adverb", True),
    "助数詞": ("suffix:counter", True),
    "接頭語": ("prefix", True),
    "接尾語": ("suffix:general", True),
    "丁寧接尾語": ("suffix:general", False),
    "短縮よみ": ("snippet", True),
    "顔文字": ("symbol:kaomoji", True),
    "記号": ("symbol", True),
}

OIUDF_TO_GBOARD: dict[str, str] = {
    "noun": "名詞",
    "noun:sahen": "サ変名詞",
    "noun:adjectival": "形容動詞",
    "proper": "固有名詞",
    "proper:person": "人名",
    "proper:person:surname": "姓",
    "proper:person:given": "名",
    "proper:place": "地名",
    "proper:org": "団体",
    "verb": "動詞",
    "adjective": "形容詞",
    "adverb": "副詞",
    "prefix": "接頭語",
    "suffix": "接尾語",
    "suffix:general": "接尾語",
    "suffix:counter": "助数詞",
    "symbol": "記号",
    "symbol:kaomoji": "顔文字",
    "snippet": "短縮よみ",
}


def _record_lossy(
    warnings: list[WarningMessage],
    line_no: int,
    msg: str,
    on_lossy: str,
) -> None:
    warnings.append(WarningMessage(line_no, msg))
    if on_lossy == "strict":
        raise ConversionAbortedError(f"Line {line_no}: {msg}")


def _lowercase_ascii_reading(
    reading: str,
    line_no: int,
    warnings: list[WarningMessage],
    on_lossy: str,
) -> str:
    if not ASCII_UPPER_RE.search(reading):
        return reading
    _record_lossy(
        warnings,
        line_no,
        f"reading '{reading}' に含まれる ASCII 大文字 (A-Z) を小文字へ正規化しました",
        on_lossy,
    )
    return ASCII_UPPER_RE.sub(lambda m: m.group(0).lower(), reading)


def _decode_legacy_bytes(raw: bytes, encoding: str) -> str:
    if encoding != "auto":
        text = raw.decode(encoding)
        return text[1:] if text.startswith("\ufeff") else text

    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp932")


def _upsert_entry(
    doc: Document,
    entry_index: dict[tuple[str, str, str, str, str], int],
    entry: Entry,
    line_no: int,
) -> None:
    default_lang = doc.directives.get("lang", "*")
    effective_lang = str(entry.flags.get("lang", default_lang))
    word_lang = str(entry.flags.get("word_lang", ""))
    key = (entry.reading, entry.word, entry.pos, effective_lang, word_lang)
    if key in entry_index:
        doc.warnings.append(
            WarningMessage(
                line_no,
                f"重複エントリ ({entry.reading}, {entry.word}, {entry.pos}, {effective_lang}, {word_lang}) を上書きしました",
            )
        )
        prev = doc.entries[entry_index[key]]
        merged_tags = sorted(set(prev.flags.get("tag", [])) | set(entry.flags.get("tag", [])))
        if merged_tags:
            entry.flags["tag"] = merged_tags
        doc.entries[entry_index[key]] = entry
    else:
        entry_index[key] = len(doc.entries)
        doc.entries.append(entry)


def import_mozc(raw: bytes, *, on_lossy: str = "preserve") -> Document:
    text = raw.decode("utf-8-sig") if raw.startswith(b"\xef\xbb\xbf") else raw.decode("utf-8")
    lines = re.split(r"\r\n|\n|\r", text)
    if lines and lines[-1] == "":
        lines.pop()

    doc = Document(directives={"oiudf": "0.3", "lang": "ja-JP"})
    entry_index: dict[tuple[str, str, str, str, str], int] = {}

    for line_no, raw_line in enumerate(lines, start=1):
        if not raw_line or all(c in (" ", "\u3000") for c in raw_line) or raw_line.startswith("#"):
            continue
        bad_ch = find_forbidden_char(raw_line)
        if bad_ch is not None:
            _record_lossy(
                doc.warnings,
                line_no,
                f"禁止された制御/双方向文字 ({bad_ch}) を含むためスキップしました",
                on_lossy,
            )
            continue
        if "\t" not in raw_line:
            _record_lossy(doc.warnings, line_no, "タブを含まない不正行をスキップしました", on_lossy)
            continue

        cols = raw_line.split("\t")
        reading = _lowercase_ascii_reading(normalize_nfc(cols[0]), line_no, doc.warnings, on_lossy)
        word = cols[1] if len(cols) > 1 else ""
        mozc_pos = normalize_nfc(cols[2]) if len(cols) > 2 and cols[2] != "" else "名詞"
        comment = cols[3] if len(cols) > 3 else ""

        if not reading or not word:
            _record_lossy(doc.warnings, line_no, "読みまたは単語が空のためスキップしました", on_lossy)
            continue

        if len(cols) > 4 and any(cols[4:]):
            _record_lossy(doc.warnings, line_no, "5列目以降のMozc余剰列を無視しました", on_lossy)

        flags: dict[str, Any] = {}
        if mozc_pos in MOZC_TO_OIUDF:
            pos, extra_flags, is_exact = MOZC_TO_OIUDF[mozc_pos]
            flags.update(extra_flags)
            if not is_exact:
                _record_lossy(
                    doc.warnings,
                    line_no,
                    f"Mozc品詞 '{mozc_pos}' を OIUDF '{pos}' へ近似変換しました",
                    on_lossy,
                )
                if on_lossy == "preserve":
                    flags["x-mozc-pos"] = mozc_pos
        else:
            pos = "noun"
            _record_lossy(
                doc.warnings,
                line_no,
                f"未知のMozc品詞 '{mozc_pos}' を 'noun' へフォールバックしました",
                on_lossy,
            )
            if on_lossy == "preserve":
                flags["x-mozc-pos"] = mozc_pos

        if pos in JA_VERB_ENDINGS and not reading.endswith(JA_VERB_ENDINGS[pos]):
            _record_lossy(
                doc.warnings,
                line_no,
                f"品詞 '{mozc_pos}' の語尾と読み '{reading}' が一致しないため 'noun' へ退避しました",
                on_lossy,
            )
            if on_lossy == "preserve":
                flags["x-mozc-pos"] = mozc_pos
            pos = "noun"

        if comment:
            flags["annotation"] = comment

        _upsert_entry(
            doc,
            entry_index,
            Entry(reading=reading, word=word, pos=pos, flags=flags),
            line_no,
        )

    return doc


def export_mozc(doc: Document, *, on_lossy: str = "preserve") -> tuple[str, list[WarningMessage]]:
    warnings: list[WarningMessage] = []
    out_lines: list[str] = []

    for idx, entry in enumerate(doc.entries, start=1):
        if entry.reading.startswith("#"):
            _record_lossy(
                warnings,
                idx,
                "Mozc形式では行頭が '#' で始まる読みはコメント行と誤認されるためスキップしました",
                on_lossy,
            )
            continue

        if entry.flags.get("typo_correction") is True:
            _record_lossy(
                warnings,
                idx,
                "Mozcは誤字訂正辞書(typo_correction)に非対応のため出力をスキップしました",
                on_lossy,
            )
            continue

        consumed_flags: set[str] = set()

        if entry.flags.get("suppress") is True:
            mozc_pos = "抑制単語"
            consumed_flags.add("suppress")
        elif entry.flags.get("suggest_only") is True:
            consumed_flags.add("suggest_only")
            saved = entry.flags.get("x-mozc-pos")
            if saved in ("サジェストのみ", "候補のみ"):
                mozc_pos = saved
                consumed_flags.add("x-mozc-pos")
            else:
                mozc_pos = "サジェストのみ"
        elif isinstance(entry.flags.get("x-mozc-pos"), str) and entry.flags["x-mozc-pos"] in MOZC_TO_OIUDF:
            mozc_pos = entry.flags["x-mozc-pos"]
            consumed_flags.add("x-mozc-pos")
            if mozc_pos == "単漢字" and entry.flags.get("standalone_only") is True:
                consumed_flags.add("standalone_only")
        elif entry.flags.get("standalone_only") is True:
            consumed_flags.add("standalone_only")
            mozc_pos = "短縮よみ"
            if entry.pos != "snippet":
                _record_lossy(
                    warnings,
                    idx,
                    f"standalone_only 付き '{entry.pos}' を非連接の Mozc '短縮よみ' へ近似出力しました",
                    on_lossy,
                )
        elif entry.pos in OIUDF_TO_MOZC_APPROX:
            mozc_pos = OIUDF_TO_MOZC_APPROX[entry.pos]
            _record_lossy(
                warnings,
                idx,
                f"OIUDF品詞 '{entry.pos}' を Mozc '{mozc_pos}' へ近似出力しました",
                on_lossy,
            )
        else:
            mozc_pos, is_exact = resolve_pos_with_fallback(entry.pos, OIUDF_TO_MOZC, "名詞")
            if not is_exact:
                _record_lossy(
                    warnings,
                    idx,
                    f"OIUDF品詞 '{entry.pos}' を Mozc '{mozc_pos}' へフォールバック出力しました",
                    on_lossy,
                )

        ann = str(entry.flags.get("annotation", ""))
        if "annotation" in entry.flags:
            consumed_flags.add("annotation")

        dropped_flags = sorted(k for k in entry.flags if k not in consumed_flags)
        if dropped_flags:
            _record_lossy(
                warnings,
                idx,
                f"Mozc出力で表現できないフラグ {dropped_flags} が破棄されます",
                on_lossy,
            )

        fields = [entry.reading, entry.word, ann]
        if any("\n" in f or "\r" in f or "\t" in f for f in fields):
            _record_lossy(
                warnings,
                idx,
                "Mozc形式では改行・タブを含められないため半角スペースへ置換しました",
                on_lossy,
            )
        r = entry.reading.replace("\r", "").replace("\n", " ").replace("\t", " ")
        w = entry.word.replace("\r", "").replace("\n", " ").replace("\t", " ")
        c = ann.replace("\r", "").replace("\n", " ").replace("\t", " ")

        if any(len(s.encode("utf-8")) > 300 for s in (r, w, c)):
            _record_lossy(warnings, idx, "Mozcのバイト長上限(300B)を超えるためスキップしました", on_lossy)
            continue

        out_lines.append(f"{r}\t{w}\t{mozc_pos}\t{c}" if c else f"{r}\t{w}\t{mozc_pos}")

    return ("\n".join(out_lines) + ("\n" if out_lines else "")), warnings


def import_msime(
    raw: bytes, *, encoding: str = "auto", on_lossy: str = "preserve"
) -> Document:
    text = _decode_legacy_bytes(raw, encoding)
    lines = re.split(r"\r\n|\n|\r", text)
    if lines and lines[-1] == "":
        lines.pop()

    doc = Document(directives={"oiudf": "0.3", "lang": "ja-JP"})
    entry_index: dict[tuple[str, str, str, str, str], int] = {}

    for line_no, raw_line in enumerate(lines, start=1):
        if not raw_line or all(c in (" ", "\u3000") for c in raw_line) or raw_line.startswith("!"):
            continue
        bad_ch = find_forbidden_char(raw_line)
        if bad_ch is not None:
            _record_lossy(
                doc.warnings,
                line_no,
                f"禁止された制御/双方向文字 ({bad_ch}) を含むためスキップしました",
                on_lossy,
            )
            continue
        if "\t" not in raw_line:
            _record_lossy(doc.warnings, line_no, "タブを含まない不正行をスキップしました", on_lossy)
            continue

        cols = raw_line.split("\t")
        reading = _lowercase_ascii_reading(normalize_nfc(cols[0]), line_no, doc.warnings, on_lossy)
        word = cols[1] if len(cols) > 1 else ""
        ms_pos = normalize_nfc(cols[2]) if len(cols) > 2 and cols[2] != "" else "名詞"
        comment = cols[3] if len(cols) > 3 else ""

        if not reading or not word:
            _record_lossy(doc.warnings, line_no, "読みまたは単語が空のためスキップしました", on_lossy)
            continue

        flags: dict[str, Any] = {}
        if ms_pos in MSIME_TO_OIUDF:
            pos, extra_flags, is_exact = MSIME_TO_OIUDF[ms_pos]
            flags.update(extra_flags)
            if not is_exact:
                _record_lossy(
                    doc.warnings,
                    line_no,
                    f"MS-IME品詞 '{ms_pos}' を OIUDF '{pos}' へ近似変換しました",
                    on_lossy,
                )
                if on_lossy == "preserve":
                    flags["x-msime-pos"] = ms_pos
        else:
            pos = "noun"
            _record_lossy(
                doc.warnings,
                line_no,
                f"未知のMS-IME品詞 '{ms_pos}' を 'noun' へフォールバックしました",
                on_lossy,
            )
            if on_lossy == "preserve":
                flags["x-msime-pos"] = ms_pos

        if pos in JA_VERB_ENDINGS:
            endings = JA_VERB_ENDINGS[pos]
            hira_end = endings[0]
            if not reading.endswith(endings) and not word.endswith(endings):
                orig_r, orig_w = reading, word
                reading = reading + hira_end
                word = word + hira_end
                _record_lossy(
                    doc.warnings,
                    line_no,
                    f"MS-IME語幹登録を検出し終止形語尾 '{hira_end}' を補完しました",
                    on_lossy,
                )
                if on_lossy == "preserve":
                    flags["x-msime-orig-reading"] = orig_r
                    flags["x-msime-orig-word"] = orig_w
            elif not reading.endswith(endings):
                _record_lossy(
                    doc.warnings,
                    line_no,
                    f"品詞 '{ms_pos}' の語尾不整合のため 'noun' へ退避しました",
                    on_lossy,
                )
                if on_lossy == "preserve":
                    flags["x-msime-pos"] = ms_pos
                pos = "noun"

        if comment:
            flags["annotation"] = comment

        _upsert_entry(
            doc,
            entry_index,
            Entry(reading=reading, word=word, pos=pos, flags=flags),
            line_no,
        )

    return doc


def export_msime(doc: Document, *, on_lossy: str = "preserve") -> tuple[str, list[WarningMessage]]:
    warnings: list[WarningMessage] = []
    out_lines = ["!Microsoft IME Dictionary Tool", ""]

    for idx, entry in enumerate(doc.entries, start=1):
        if entry.reading.startswith("!"):
            _record_lossy(
                warnings,
                idx,
                "MS-IME形式では行頭が '!' で始まる読みはヘッダ・コメント行と誤認されるためスキップしました",
                on_lossy,
            )
            continue

        if entry.flags.get("typo_correction") is True:
            _record_lossy(
                warnings,
                idx,
                "MS-IMEは誤字訂正辞書(typo_correction)に非対応のため出力をスキップしました",
                on_lossy,
            )
            continue

        consumed_flags: set[str] = set()

        if entry.flags.get("suppress") is True:
            ms_pos = "抑制単語"
            consumed_flags.add("suppress")
        elif entry.flags.get("suggest_only") is True:
            ms_pos = "短縮よみ"
            consumed_flags.add("suggest_only")
            _record_lossy(warnings, idx, "suggest_only を MS-IME '短縮よみ' へ近似しました", on_lossy)
        elif isinstance(entry.flags.get("x-msime-pos"), str) and entry.flags["x-msime-pos"] in MSIME_TO_OIUDF:
            ms_pos = entry.flags["x-msime-pos"]
            consumed_flags.add("x-msime-pos")
            if ms_pos == "単漢字" and entry.flags.get("standalone_only") is True:
                consumed_flags.add("standalone_only")
        elif entry.flags.get("standalone_only") is True:
            consumed_flags.add("standalone_only")
            if entry.pos == "noun" and len(entry.word) == 1:
                ms_pos = "単漢字"
            else:
                ms_pos = "短縮よみ"
                if entry.pos != "snippet":
                    _record_lossy(
                        warnings,
                        idx,
                        f"standalone_only 付き '{entry.pos}' を非連接の MS-IME '短縮よみ' へ近似しました",
                        on_lossy,
                    )
        elif entry.pos in OIUDF_TO_MSIME_APPROX:
            ms_pos = OIUDF_TO_MSIME_APPROX[entry.pos]
            _record_lossy(warnings, idx, f"OIUDF '{entry.pos}' を MS-IME '{ms_pos}' へ近似しました", on_lossy)
        else:
            ms_pos, is_exact = resolve_pos_with_fallback(entry.pos, OIUDF_TO_MSIME, "名詞")
            if not is_exact:
                _record_lossy(
                    warnings,
                    idx,
                    f"OIUDF '{entry.pos}' を MS-IME '{ms_pos}' へフォールバックしました",
                    on_lossy,
                )

        ann = str(entry.flags.get("annotation", ""))
        if "annotation" in entry.flags:
            consumed_flags.add("annotation")

        dropped_flags = sorted(k for k in entry.flags if k not in consumed_flags)
        if dropped_flags:
            _record_lossy(
                warnings,
                idx,
                f"MS-IME出力で表現できないフラグ {dropped_flags} が破棄されます",
                on_lossy,
            )

        fields = [entry.reading, entry.word, ann]
        if any("\n" in f or "\r" in f or "\t" in f for f in fields):
            _record_lossy(
                warnings,
                idx,
                "MS-IME形式では改行・タブを含められないため半角スペースへ置換しました",
                on_lossy,
            )
        r = entry.reading.replace("\r", "").replace("\n", " ").replace("\t", " ")
        w = entry.word.replace("\r", "").replace("\n", " ").replace("\t", " ")
        c = ann.replace("\r", "").replace("\n", " ").replace("\t", " ")

        if len(r) > 32 or len(w) > 60:
            _record_lossy(warnings, idx, "MS-IMEの文字数上限(読み32/語60)を超えるためスキップしました", on_lossy)
            continue

        out_lines.append(f"{r}\t{w}\t{ms_pos}\t{c}" if c else f"{r}\t{w}\t{ms_pos}")

    return "\r\n".join(out_lines) + "\r\n", warnings


def import_gboard(raw: bytes, *, on_lossy: str = "preserve") -> Document:
    text = raw.decode("utf-8-sig") if raw.startswith(b"\xef\xbb\xbf") else raw.decode("utf-8")
    lines = re.split(r"\r\n|\n|\r", text)
    if lines and lines[-1] == "":
        lines.pop()

    doc = Document(directives={"oiudf": "0.3"})
    parsed_rows: list[tuple[int, str, str, str, str, dict[str, Any]]] = []
    gboard_version: int | None = None
    seen_data = False

    for line_no, raw_line in enumerate(lines, start=1):
        if not raw_line or all(c in (" ", "\u3000") for c in raw_line):
            continue
        if raw_line.startswith("#"):
            if gboard_version is None and not seen_data:
                m = GBOARD_HEADER_RE.match(raw_line)
                if m:
                    gboard_version = int(m.group(1))
                    if gboard_version not in (1, 2):
                        _record_lossy(
                            doc.warnings,
                            line_no,
                            f"未知のGboardヘッダーバージョン version:{gboard_version} を version:2 相当として読み込みます",
                            on_lossy,
                        )
            continue

        if not seen_data:
            seen_data = True
            if gboard_version is None:
                _record_lossy(
                    doc.warnings,
                    line_no,
                    "Gboardヘッダーが見つからないため version:2 相当として読み込みます",
                    on_lossy,
                )

        bad_ch = find_forbidden_char(raw_line)
        if bad_ch is not None:
            _record_lossy(
                doc.warnings,
                line_no,
                f"禁止された制御/双方向文字 ({bad_ch}) を含むためスキップしました",
                on_lossy,
            )
            continue

        cols = raw_line.split("\t")
        if len(cols) < 2:
            _record_lossy(doc.warnings, line_no, "タブを含まない不正行をスキップしました", on_lossy)
            continue

        shortcut = _lowercase_ascii_reading(normalize_nfc(cols[0]), line_no, doc.warnings, on_lossy)
        word = cols[1]
        lang = normalize_nfc(cols[2]) if len(cols) > 2 else ""
        if gboard_version == 1:
            if len(cols) > 3 and cols[3]:
                _record_lossy(
                    doc.warnings,
                    line_no,
                    "Gboard version:1 ファイルの4列目以降を無視しました",
                    on_lossy,
                )
            gb_pos = ""
        else:
            gb_pos = normalize_nfc(cols[3]) if len(cols) > 3 else ""

        if not shortcut:
            _record_lossy(
                doc.warnings,
                line_no,
                f"Gboardの空shortcutエントリ ('{word}') はOIUDFのreading必須制約によりスキップしました",
                on_lossy,
            )
            continue
        if not word:
            _record_lossy(doc.warnings, line_no, "単語が空のためスキップしました", on_lossy)
            continue

        flags: dict[str, Any] = {}
        if gb_pos in GBOARD_TO_OIUDF:
            pos, is_exact = GBOARD_TO_OIUDF[gb_pos]
            if not is_exact:
                _record_lossy(
                    doc.warnings,
                    line_no,
                    f"Gboard品詞 '{gb_pos}' を OIUDF '{pos}' へ近似変換しました",
                    on_lossy,
                )
                if on_lossy == "preserve":
                    flags["x-gboard-pos"] = gb_pos
        else:
            pos = "noun"
            _record_lossy(
                doc.warnings,
                line_no,
                f"未知のGboard品詞 '{gb_pos}' を 'noun' へフォールバックしました",
                on_lossy,
            )
            if on_lossy == "preserve":
                flags["x-gboard-pos"] = gb_pos

        valid_lang = normalize_bcp47(lang) or "" if lang else ""
        if lang and not valid_lang:
            _record_lossy(doc.warnings, line_no, f"不正な言語タグ '{lang}' を無視しました", on_lossy)

        parsed_rows.append((line_no, shortcut, word, pos, valid_lang, flags))

    distinct_langs = {row[4] for row in parsed_rows}
    uniform_lang = next(iter(distinct_langs)) if len(distinct_langs) == 1 else ""
    if uniform_lang:
        doc.directives["lang"] = uniform_lang

    entry_index: dict[tuple[str, str, str, str, str], int] = {}
    for line_no, shortcut, word, pos, valid_lang, flags in parsed_rows:
        if valid_lang and not uniform_lang:
            flags["lang"] = valid_lang
        _upsert_entry(
            doc,
            entry_index,
            Entry(reading=shortcut, word=word, pos=pos, flags=flags),
            line_no,
        )

    return doc


def export_gboard(doc: Document, *, on_lossy: str = "preserve") -> tuple[str, list[WarningMessage]]:
    warnings: list[WarningMessage] = []
    out_lines = ["# Gboard Dictionary version:2"]
    default_lang = doc.directives.get("lang", "*")

    for idx, entry in enumerate(doc.entries, start=1):
        if entry.reading.startswith("#"):
            _record_lossy(
                warnings,
                idx,
                "Gboard形式では行頭が '#' で始まる読みはコメント行と誤認されるためスキップしました",
                on_lossy,
            )
            continue

        if entry.flags.get("suppress") is True:
            _record_lossy(warnings, idx, "Gboardは抑制単語に非対応のため出力をスキップしました", on_lossy)
            continue

        if entry.flags.get("typo_correction") is True:
            _record_lossy(
                warnings,
                idx,
                "Gboardは誤字訂正辞書(typo_correction)に非対応のため出力をスキップしました",
                on_lossy,
            )
            continue

        consumed_flags: set[str] = set()
        if "lang" in entry.flags:
            consumed_flags.add("lang")

        if isinstance(entry.flags.get("x-gboard-pos"), str) and entry.flags["x-gboard-pos"] in GBOARD_TO_OIUDF:
            gb_pos = entry.flags["x-gboard-pos"]
            consumed_flags.add("x-gboard-pos")
        elif entry.flags.get("standalone_only") is True:
            consumed_flags.add("standalone_only")
            gb_pos = "短縮よみ"
            if entry.pos != "snippet":
                _record_lossy(
                    warnings,
                    idx,
                    f"standalone_only 付き '{entry.pos}' を非連接の Gboard '短縮よみ' へ近似しました",
                    on_lossy,
                )
        else:
            gb_pos, is_exact = resolve_pos_with_fallback(entry.pos, OIUDF_TO_GBOARD, "名詞")
            if not is_exact:
                _record_lossy(
                    warnings,
                    idx,
                    f"OIUDF品詞 '{entry.pos}' を Gboard '{gb_pos}' へフォールバックしました",
                    on_lossy,
                )

        dropped_flags = sorted(k for k in entry.flags if k not in consumed_flags)
        if dropped_flags:
            _record_lossy(
                warnings,
                idx,
                f"Gboard出力で表現できないフラグ {dropped_flags} が破棄されます",
                on_lossy,
            )

        if any("\n" in f or "\r" in f or "\t" in f for f in (entry.reading, entry.word)):
            _record_lossy(
                warnings,
                idx,
                "Gboard形式では改行・タブを含められないため半角スペースへ置換しました",
                on_lossy,
            )
        eff_lang = str(entry.flags.get("lang", default_lang))
        lang = "" if eff_lang == "*" else eff_lang
        r = entry.reading.replace("\r", "").replace("\n", " ").replace("\t", " ")
        w = entry.word.replace("\r", "").replace("\n", " ").replace("\t", " ")
        out_lines.append(f"{r}\t{w}\t{lang}\t{gb_pos}")

    return "\n".join(out_lines) + "\n", warnings


def _write_report(
    report_path: Path,
    *,
    command: str,
    fmt: str,
    input_path: Path,
    on_lossy: str,
    entry_count: int,
    warnings: list[WarningMessage],
    aborted: bool = False,
    error: str | None = None,
) -> None:
    payload: dict[str, Any] = {
        "command": command,
        "format": fmt,
        "input": str(input_path),
        "on_lossy": on_lossy,
        "entry_count": entry_count,
        "warning_count": len(warnings),
        "warnings": [w.to_dict() for w in warnings],
        "aborted": aborted,
    }
    if error is not None:
        payload["error"] = error
    report_path.write_bytes(
        (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="OIUDF v0.3-draft format converter (mozc, msime, gboard)"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    imp = subparsers.add_parser("import", help="Convert external dictionary to OIUDF")
    imp.add_argument("--from", dest="fmt", choices=("mozc", "msime", "gboard"), required=True)
    imp.add_argument("--encoding", default="auto", help="Input encoding for msime (auto, utf-16le, cp932, utf-8)")
    imp.add_argument("--on-lossy", choices=("preserve", "warn", "strict"), default="preserve")
    imp.add_argument("--report", type=Path, help="Write structured JSON lossy/warning report to file")
    imp.add_argument("input", type=Path)
    imp.add_argument("-o", "--output", type=Path)

    exp = subparsers.add_parser("export", help="Convert OIUDF to external dictionary")
    exp.add_argument("--to", dest="fmt", choices=("mozc", "msime", "gboard"), required=True)
    exp.add_argument("--encoding", default="default", help="Output encoding for msime (default=utf-16le with BOM, or utf-8)")
    exp.add_argument("--on-lossy", choices=("preserve", "warn", "strict"), default="preserve")
    exp.add_argument("--report", type=Path, help="Write structured JSON lossy/warning report to file")
    exp.add_argument("input", type=Path)
    exp.add_argument("-o", "--output", type=Path)

    args = parser.parse_args(argv)

    try:
        if args.command == "import":
            raw = args.input.read_bytes()
            if args.fmt == "mozc":
                doc = import_mozc(raw, on_lossy=args.on_lossy)
            elif args.fmt == "msime":
                doc = import_msime(raw, encoding=args.encoding, on_lossy=args.on_lossy)
            else:
                doc = import_gboard(raw, on_lossy=args.on_lossy)

            for w in doc.warnings:
                print(f"[WARN] line {w.line}: {w.message}", file=sys.stderr)

            if args.report:
                _write_report(
                    args.report,
                    command="import",
                    fmt=args.fmt,
                    input_path=args.input,
                    on_lossy=args.on_lossy,
                    entry_count=len(doc.entries),
                    warnings=doc.warnings,
                )

            out_text = serialize_oiudf(doc)
            if args.output:
                args.output.write_bytes(out_text.encode("utf-8"))
            else:
                sys.stdout.write(out_text)
            return 0

        if args.command == "export":
            doc = read_oiudf_file(args.input)
            if args.fmt == "mozc":
                out_text, warnings = export_mozc(doc, on_lossy=args.on_lossy)
                out_bytes = out_text.encode("utf-8")
            elif args.fmt == "msime":
                out_text, warnings = export_msime(doc, on_lossy=args.on_lossy)
                if args.encoding == "utf-8":
                    out_bytes = out_text.encode("utf-8")
                else:
                    out_bytes = b"\xff\xfe" + out_text.encode("utf-16-le")
            else:
                out_text, warnings = export_gboard(doc, on_lossy=args.on_lossy)
                out_bytes = out_text.encode("utf-8")

            for w in warnings:
                print(f"[WARN] entry {w.line}: {w.message}", file=sys.stderr)

            if args.report:
                _write_report(
                    args.report,
                    command="export",
                    fmt=args.fmt,
                    input_path=args.input,
                    on_lossy=args.on_lossy,
                    entry_count=len(doc.entries),
                    warnings=warnings,
                )

            if args.output:
                args.output.write_bytes(out_bytes)
            else:
                sys.stdout.write(out_text)
            return 0

    except (OiudfFormatError, ConversionAbortedError, UnicodeDecodeError) as exc:
        if args.report:
            _write_report(
                args.report,
                command=args.command,
                fmt=args.fmt,
                input_path=args.input,
                on_lossy=args.on_lossy,
                entry_count=0,
                warnings=[],
                aborted=True,
                error=str(exc),
            )
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
