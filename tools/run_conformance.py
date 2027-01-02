#!/usr/bin/env python3
"""Run OIUDF v0.3-draft parser and converter conformance suites."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from convert import (
    ConversionAbortedError,
    export_gboard,
    export_mozc,
    export_msime,
    import_gboard,
    import_mozc,
    import_msime,
)
from oiudf import (
    OiudfFormatError,
    parse_oiudf,
    parse_oiudf_bytes,
    read_oiudf_file,
    serialize_oiudf,
)


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser_dir = repo_root / "conformance" / "parser"
    errors_dir = parser_dir / "errors"
    conv_dir = repo_root / "conformance" / "converters"

    failed = 0

    # 1. Canonical parser positive & row-warning tests + deterministic round-trip
    for tsv_path in sorted(parser_dir.glob("*.tsv")):
        expected_path = tsv_path.with_suffix(".expected.json")
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        doc = read_oiudf_file(tsv_path)
        actual = doc.to_dict()

        if actual != expected:
            failed += 1
            print(f"[FAIL] parser/{tsv_path.name}")
            print("  Expected:", json.dumps(expected, ensure_ascii=False))
            print("  Actual:  ", json.dumps(actual, ensure_ascii=False))
            continue

        canonical_1 = serialize_oiudf(doc)
        roundtrip_doc = parse_oiudf(canonical_1)
        canonical_2 = serialize_oiudf(roundtrip_doc)

        if [e.to_dict() for e in roundtrip_doc.entries] != actual["entries"]:
            failed += 1
            print(f"[FAIL] parser/{tsv_path.name} (round-trip entries mismatch)")
            continue
        if canonical_1 != canonical_2:
            failed += 1
            print(f"[FAIL] parser/{tsv_path.name} (canonical serialization not idempotent)")
            continue

        print(
            f"[PASS] parser/{tsv_path.name} "
            f"({len(doc.entries)} entries, {len(doc.warnings)} warnings, canonical round-trip OK)"
        )

    # 2. Canonical parser file-level rejection tests
    for err_path in sorted(errors_dir.iterdir()):
        if not err_path.is_file():
            continue
        try:
            parse_oiudf_bytes(err_path.read_bytes())
        except OiudfFormatError as exc:
            print(f"[PASS] parser/errors/{err_path.name} rejected ({exc})")
        else:
            failed += 1
            print(f"[FAIL] parser/errors/{err_path.name} was accepted instead of rejected!")

    # 3. Converter tests (Mozc, MS-IME, Gboard)
    # 3a. Mozc
    mozc_raw = (conv_dir / "mozc_in.tsv").read_bytes()
    mozc_expected = json.loads((conv_dir / "mozc_in.expected.json").read_text(encoding="utf-8"))
    mozc_doc = import_mozc(mozc_raw, on_lossy="preserve")
    if mozc_doc.to_dict() != mozc_expected:
        failed += 1
        print("[FAIL] converters/mozc_in.tsv")
        print("  Expected:", json.dumps(mozc_expected, ensure_ascii=False))
        print("  Actual:  ", json.dumps(mozc_doc.to_dict(), ensure_ascii=False))
    else:
        mozc_exported, _ = export_mozc(mozc_doc, on_lossy="preserve")
        if "ひき\t匹\t助数詞" not in mozc_exported or "おもふ\t思ふ\t動詞ハ行四段" not in mozc_exported:
            failed += 1
            print("[FAIL] converters/mozc round-trip POS restoration failed")
        else:
            try:
                import_mozc(mozc_raw, on_lossy="strict")
            except ConversionAbortedError:
                print("[PASS] converters/mozc_in.tsv (import, x-mozc-pos round-trip, strict abort OK)")
            else:
                failed += 1
                print("[FAIL] converters/mozc_in.tsv strict mode did not abort on lossy POS")

    # 3b. MS-IME (UTF-16LE with BOM, including 抑制単語 / さ変形動名詞 / 独立語)
    msime_raw = (conv_dir / "msime_utf16le.txt").read_bytes()
    msime_expected = json.loads((conv_dir / "msime_in.expected.json").read_text(encoding="utf-8"))
    msime_doc = import_msime(msime_raw, encoding="auto", on_lossy="preserve")
    if msime_doc.to_dict() != msime_expected:
        failed += 1
        print("[FAIL] converters/msime_utf16le.txt")
        print("  Expected:", json.dumps(msime_expected, ensure_ascii=False))
        print("  Actual:  ", json.dumps(msime_doc.to_dict(), ensure_ascii=False))
    else:
        msime_exported, _ = export_msime(msime_doc, on_lossy="preserve")
        required_msime = (
            "だい\t第\t冠数詞",
            "ひせつび\t非接尾語\t名詞非接尾",
            "ごへんかん\t誤変換候補\t抑制単語",
            "あんしん\t安心\tさ変形動名詞",
            "はい\tはい\t独立語",
        )
        if any(line not in msime_exported for line in required_msime):
            failed += 1
            print("[FAIL] converters/msime round-trip POS restoration failed")
        else:
            print("[PASS] converters/msime_utf16le.txt (UTF-16LE import & round-trip OK)")

    # 3c. Gboard v2 + v1 header enforcement
    gb_raw = (conv_dir / "gboard_v2.txt").read_bytes()
    gb_expected = json.loads((conv_dir / "gboard_v2.expected.json").read_text(encoding="utf-8"))
    gb_doc = import_gboard(gb_raw, on_lossy="preserve")
    if gb_doc.to_dict() != gb_expected:
        failed += 1
        print("[FAIL] converters/gboard_v2.txt")
        print("  Expected:", json.dumps(gb_expected, ensure_ascii=False))
        print("  Actual:  ", json.dumps(gb_doc.to_dict(), ensure_ascii=False))
    else:
        gb_exported, _ = export_gboard(gb_doc, on_lossy="preserve")
        if "btw\tby the way\ten-US\t短縮よみ" not in gb_exported:
            failed += 1
            print("[FAIL] converters/gboard export failed")
        else:
            gb_v1_doc = import_gboard(
                b"# Gboard Dictionary version:1\n\xe3\x81\x82\t\xe4\xba\x9c\tja-JP\t\xe5\xa7\x93\n",
                on_lossy="preserve",
            )
            if gb_v1_doc.entries[0].pos != "noun" or len(gb_v1_doc.warnings) != 1:
                failed += 1
                print("[FAIL] converters/gboard version:1 did not ignore 4th column with warning")
            else:
                print("[PASS] converters/gboard_v2.txt & version:1 header check OK")

    # 3c-2. Gboard empty language tag (all-languages) round-trip & word_lang strict abort
    gb_all_raw = "# Gboard Dictionary version:2\nあ\t亜\t\t名詞\n".encode("utf-8")
    gb_all_doc = import_gboard(gb_all_raw, on_lossy="strict")
    gb_all_exp, gb_all_warns = export_gboard(gb_all_doc, on_lossy="strict")
    if "lang" in gb_all_doc.directives or "あ\t亜\t\t名詞" not in gb_all_exp or gb_all_warns:
        failed += 1
        print("[FAIL] converters/gboard empty language tag round-trip failed")
    else:
        star_doc = parse_oiudf("#@oiudf 0.3\n#@lang ja-JP\nあ\t亜\tnoun\tlang=*\n")
        star_exp, star_warns = export_gboard(star_doc, on_lossy="strict")
        if "あ\t亜\t\t名詞" not in star_exp or star_warns:
            failed += 1
            print("[FAIL] converters/gboard lang=* export to empty language failed")
        else:
            wl_doc = parse_oiudf("#@oiudf 0.3\n#@lang ja-JP\nてすと\tTest\tnoun\tword_lang=en-US\n")
            try:
                export_gboard(wl_doc, on_lossy="strict")
            except ConversionAbortedError:
                print("[PASS] converters/gboard empty-lang round-trip & word_lang strict abort OK")
            else:
                failed += 1
                print("[FAIL] export_gboard --on-lossy strict did NOT abort on word_lang!")

    # 3d. Export --on-lossy strict must abort on dropped tag / x-* flags across ALL 3 exporters
    lossy_doc = parse_oiudf("#@oiudf 0.3\nあ\t亜\tnoun\ttag=dev,x-demo-flag\n")
    for name, fn in (("mozc", export_mozc), ("msime", export_msime), ("gboard", export_gboard)):
        try:
            fn(lossy_doc, on_lossy="strict")
        except ConversionAbortedError:
            _, warns = fn(lossy_doc, on_lossy="warn")
            if not warns:
                failed += 1
                print(f"[FAIL] export_{name} did not emit warnings for dropped tag/x-* flags")
            else:
                print(f"[PASS] export_{name} strict abort & warn on dropped tag/x-* flags OK")
        else:
            failed += 1
            print(f"[FAIL] export_{name} --on-lossy strict did NOT abort on dropped tag/x-* flags!")

    # 3e. Comment-prefix readings (# for Mozc/Gboard, ! for MS-IME) must warn & skip (abort in strict)
    hash_doc = parse_oiudf("#@oiudf 0.3\n\\#include\t#include <stdio.h>\tsnippet\n")
    for name, fn in (("mozc", export_mozc), ("gboard", export_gboard)):
        try:
            fn(hash_doc, on_lossy="strict")
        except ConversionAbortedError:
            out_txt, warns = fn(hash_doc, on_lossy="warn")
            if not warns or "#include\t" in out_txt:
                failed += 1
                print(f"[FAIL] export_{name} did not skip '#' reading with warning")
            else:
                print(f"[PASS] export_{name} '#' reading skip & strict abort OK")
        else:
            failed += 1
            print(f"[FAIL] export_{name} --on-lossy strict did NOT abort on '#' reading!")

    bang_doc = parse_oiudf("#@oiudf 0.3\n!important\t!important\tsnippet\n")
    try:
        export_msime(bang_doc, on_lossy="strict")
    except ConversionAbortedError:
        out_txt, warns = export_msime(bang_doc, on_lossy="warn")
        if not warns or "!important\t" in out_txt:
            failed += 1
            print("[FAIL] export_msime did not skip '!' reading with warning")
        else:
            print("[PASS] export_msime '!' reading skip & strict abort OK")
    else:
        failed += 1
        print("[FAIL] export_msime --on-lossy strict did NOT abort on '!' reading!")

    # 3f. Converter lowercases ASCII A-Z in reading with lossy warning (and aborts in strict)
    gb_upper_raw = "# Gboard Dictionary version:2\nBTW\tby the way\ten-US\t短縮よみ\n".encode("utf-8")
    gb_upper_doc = import_gboard(gb_upper_raw, on_lossy="preserve")
    if (
        len(gb_upper_doc.entries) != 1
        or gb_upper_doc.entries[0].reading != "btw"
        or len(gb_upper_doc.warnings) != 1
    ):
        failed += 1
        print("[FAIL] import_gboard did not lowercase ASCII A-Z reading with warning")
    else:
        try:
            import_gboard(gb_upper_raw, on_lossy="strict")
        except ConversionAbortedError:
            print("[PASS] import_gboard uppercase reading lowercase normalization & strict abort OK")
        else:
            failed += 1
            print("[FAIL] import_gboard --on-lossy strict did NOT abort on uppercase reading!")

    # 3g. v0.3 features: annotation <-> comment round-trip, description strict abort,
    #     MS-IME 単漢字 <-> noun+standalone_only round-trip, standalone_only -> 短縮よみ fallback,
    #     and typo_correction skip + strict abort.
    ann_mozc_raw = "はな\t花\t名詞\t植物\n".encode("utf-8")
    ann_mozc_doc = import_mozc(ann_mozc_raw, on_lossy="strict")
    ann_mozc_exp, ann_mozc_warns = export_mozc(ann_mozc_doc, on_lossy="strict")
    if (
        ann_mozc_doc.entries[0].flags.get("annotation") != "植物"
        or "はな\t花\t名詞\t植物" not in ann_mozc_exp
        or ann_mozc_warns
    ):
        failed += 1
        print("[FAIL] converters/mozc annotation <-> comment round-trip failed")
    else:
        print("[PASS] converters/mozc annotation <-> comment round-trip OK")

    desc_doc = parse_oiudf("#@oiudf 0.3\nはな\t花\tnoun\tannotation=植物,description=植物の生殖器官\n")
    for name, fn in (("mozc", export_mozc), ("msime", export_msime), ("gboard", export_gboard)):
        try:
            fn(desc_doc, on_lossy="strict")
        except ConversionAbortedError:
            print(f"[PASS] export_{name} strict abort on description OK")
        else:
            failed += 1
            print(f"[FAIL] export_{name} --on-lossy strict did NOT abort on description!")

    tankanji_raw = "!Microsoft IME Dictionary Tool\r\nあし\t蘆\t単漢字\tイネ科\r\n".encode("utf-8")
    tankanji_doc = import_msime(tankanji_raw, encoding="utf-8", on_lossy="strict")
    tankanji_ms_exp, tankanji_ms_warns = export_msime(tankanji_doc, on_lossy="strict")
    tankanji_mozc_exp, tankanji_mozc_warns = export_mozc(tankanji_doc, on_lossy="warn")
    if (
        tankanji_doc.entries[0].pos != "noun"
        or tankanji_doc.entries[0].flags.get("standalone_only") is not True
        or "あし\t蘆\t単漢字\tイネ科" not in tankanji_ms_exp
        or tankanji_ms_warns
        or "あし\t蘆\t短縮よみ\tイネ科" not in tankanji_mozc_exp
        or not tankanji_mozc_warns
    ):
        failed += 1
        print("[FAIL] converters standalone_only / MS-IME 単漢字 round-trip or Mozc 短縮よみ fallback failed")
    else:
        print("[PASS] converters standalone_only (MS-IME 単漢字 exact round-trip & Mozc 短縮よみ fallback) OK")

    typo_doc = parse_oiudf("#@oiudf 0.3\nにやりーいこーる\tニアリーイコール\tnoun\ttypo_correction\n")
    for name, fn in (("mozc", export_mozc), ("msime", export_msime), ("gboard", export_gboard)):
        try:
            fn(typo_doc, on_lossy="strict")
        except ConversionAbortedError:
            out_txt, warns = fn(typo_doc, on_lossy="warn")
            if not warns or "ニアリーイコール" in out_txt:
                failed += 1
                print(f"[FAIL] export_{name} did not skip typo_correction with warning")
            else:
                print(f"[PASS] export_{name} typo_correction skip & strict abort OK")
        else:
            failed += 1
            print(f"[FAIL] export_{name} --on-lossy strict did NOT abort on typo_correction!")

    # 4. Examples check
    ex_basic = read_oiudf_file(repo_root / "examples" / "basic.oiudf.tsv")
    if ex_basic.warnings:
        failed += 1
        print(f"[FAIL] examples/basic.oiudf.tsv had warnings: {ex_basic.warnings}")
    else:
        print(f"[PASS] examples/basic.oiudf.tsv ({len(ex_basic.entries)} entries, 0 warnings)")

    if failed:
        print(f"\n{failed} test(s) failed.", file=sys.stderr)
        return 1

    print("\nAll OIUDF v0.3-draft parser, error, and converter conformance tests passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
