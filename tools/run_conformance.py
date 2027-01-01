#!/usr/bin/env python3
"""Run OIUDF conformance tests and round-trip checks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from oiudf import parse_oiudf, read_text_auto, serialize_mozc, serialize_oiudf


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    conformance_dir = repo_root / "conformance"
    tsv_files = sorted(conformance_dir.glob("*.tsv"))

    if not tsv_files:
        print("No conformance test files found.", file=sys.stderr)
        return 1

    failed = 0
    for tsv_path in tsv_files:
        expected_path = tsv_path.with_suffix(".expected.json")
        expected = json.loads(expected_path.read_text(encoding="utf-8"))
        doc = parse_oiudf(read_text_auto(tsv_path))
        actual = doc.to_dict()

        if actual != expected:
            failed += 1
            print(f"[FAIL] {tsv_path.name}")
            print("  Expected:", json.dumps(expected, ensure_ascii=False))
            print("  Actual:  ", json.dumps(actual, ensure_ascii=False))
            continue

        # Round-trip check: serialize_oiudf -> parse_oiudf must preserve entries.
        roundtrip_doc = parse_oiudf(serialize_oiudf(doc))
        if [e.to_dict() for e in roundtrip_doc.entries] != actual["entries"]:
            failed += 1
            print(f"[FAIL] {tsv_path.name} (round-trip mismatch)")
            continue

        print(
            f"[PASS] {tsv_path.name} "
            f"({len(doc.entries)} entries, {len(doc.warnings)} warnings, round-trip OK)"
        )

    # Smoke-check examples and Mozc export.
    for ex_path in sorted((repo_root / "examples").glob("*.tsv")):
        doc = parse_oiudf(read_text_auto(ex_path))
        if doc.warnings:
            failed += 1
            print(f"[FAIL] examples/{ex_path.name} produced warnings: {doc.warnings}")
            continue
        mozc_out = serialize_mozc(doc)
        if not mozc_out.strip():
            failed += 1
            print(f"[FAIL] examples/{ex_path.name} Mozc export is empty")
            continue
        print(f"[PASS] examples/{ex_path.name} ({len(doc.entries)} entries, Mozc export OK)")

    if failed:
        print(f"\n{failed} test(s) failed.", file=sys.stderr)
        return 1

    print("\nAll conformance tests and example checks passed!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
