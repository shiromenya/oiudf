# OIUDF Conformance Test Suite

このディレクトリは、任意のプログラミング言語（Rust / Swift / C++ / TypeScript / Kotlin / Python 等）で OIUDF パーサーを実装する際、仕様準拠を検証するための適合テストスイートです。

## テストファイル構成

各テストは入力ファイル `NN_<name>.tsv` と期待出力 `NN_<name>.expected.json` のペアで構成されます。

| テスト | 検証内容 |
| :--- | :--- |
| `01_basic` | 基本構文、`#@` ディレクティブ（未知キー無視・`x-*` 保持）、2列省略時の `名詞` 補完、`動詞:五段` 活用行の自動推定 |
| `02_escapes_and_whitespace` | 行頭 `\#`、`\n`/`\t`/`\\`、顔文字の未知エスケープ保持、前後スペース非トリム、列末尾の単独 `\` |
| `03_mozc_aliases_and_flags` | Mozc 品詞エイリアス、`抑制単語`/`サジェストのみ` のフラグ変換、フラグ競合解決、`=` の初回分割、空要素無視 |
| `04_duplicates_and_invalid` | `(reading, word, pos)` 単位の後勝ち重複解決、異品詞共存、データ行以降の `#@` 無視、不正行スキップ、活用語尾不整合フォールバック |
| `05_bom_crlf_nfd` | UTF-8 BOM 付き先頭行、CRLF (`\r\n`) 改行、Unicode NFD（macOS 由来濁点・半濁点）の NFC 正規化および正規化後の重複統合 |

## `.expected.json` のスキーマ

```json
{
  "directives": {
    "oiudf": "0.1",
    "x-demo-meta": "custom-value"
  },
  "entries": [
    {
      "reading": "めるたいぷ",
      "word": "Meltype",
      "pos": "固有名詞",
      "comment": "新興IME",
      "flags": {
        "suppress": true,
        "priority": "high"
      }
    }
  ],
  "warning_count": 0
}
```

* `directives`：認識した標準ディレクティブおよび `x-*` ディレクティブのキー・値マップ（未知の標準ディレクティブは含めない）。
* `entries`：パース・正規化・重複解決後のエントリ配列（初出順を維持し、同一 `(reading, word, pos)` の後続行で上書き）。
* `flags`：値なしフラグ（`suppress`, `suggest_only` 等）は `true`、値付きフラグ（`priority=high` 等）は文字列値として表現。
* `warning_count`：スキップした不正行およびフォールバック警告の件数。

## ラウンドトリップ検証（推奨）

エクスポーターも実装する場合は、各テストのパース結果を OIUDF 形式へ再シリアライズし、再パースした `entries` が元の `entries` と完全一致することもあわせて検証してください（`tools/run_conformance.py` 参照）。
