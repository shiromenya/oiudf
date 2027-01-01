# OIUDF v0.2-draft Conformance Test Suite

このディレクトリは、OIUDF `v0.2-draft` 正規パーサー実装および外部形式コンバーター実装の仕様準拠を検証する適合テストスイートです。

## ディレクトリ構成

### 1. `parser/` — 正規 OIUDF パーサー正常系・行警告テスト

各テストは入力 `NN_<name>.tsv` と期待出力 `NN_<name>.expected.json` のペアです。

| テスト | 検証内容 |
| :--- | :--- |
| `01_canonical_basic` | `#@oiudf 0.2-draft` および標準ディレクティブ（値内の `#` や前後空白トリム、未知ディレクティブ警告）、ASCII 階層品詞の保持、未知細分類品詞の前方互換保持 |
| `02_escapes_and_flags` | `\#`/`\n`/`\t`/`\r`/`\\`、前後空白保持、型付きフラグ（`suppress`, `suggest_only`, `cost`, `lang`, `tag`, `x-*`）、フラグ値内の `\,` エスケープ、`suppress` と他フラグ共存時の往復保持 |
| `03_dedup_and_validation_warnings` | `(reading, word, pos)` 初出位置維持の後勝ち上書き、未定義エスケープ `\(^o^)/` や単独末尾 `\` の拒否、日本語品詞や `ja-JP` の拒否、`verb:godan` 第2階層止まりや語尾不整合の拒否、不正フラグ・6列行のスキップ |
| `04_bom_crlf_nfd` | UTF-8 BOM 除去、CRLF 正規化、Unicode NFD→NFC 正規化および正規化後の重複検出 |

### 2. `parser/errors/` — ファイル全体の拒否テスト

以下のファイルはすべて OIUDF パーサーが**ファイル全体のフォーマットエラー**として拒否しなければなりません。

* `err_01_missing_header.tsv`：`#@oiudf` ヘッダを持たない既存 TSV（Gboard 形式）
* `err_02_empty_without_header.tsv`：コメント行のみで `#@oiudf` が存在しないファイル
* `err_03_unsupported_major.tsv`：未対応メジャーバージョン（`#@oiudf 2.0`）
* `err_04_unsupported_draft_minor.tsv`：異なるドラフトマイナーバージョン（`#@oiudf 0.1`）
* `err_05_utf16le_rejected.bin`：UTF-16LE バイト列（OIUDF パーサーは UTF-8 のみ受理）

### 3. `converters/` — 外部形式コンバーター（`CONVERTERS.md`）テスト

* `mozc_in.tsv` / `.expected.json`：リテラルの `\t`/`\n`/`\` を含む Mozc TSV、`助数詞` ⇔ `suffix:counter` 往復、`候補のみ` / `動詞ハ行四段` の近似警告と `x-mozc-pos` による無損失往復
* `msime_utf16le.txt` / `msime_in.expected.json`：UTF-16LE（BOM付）＋ `!` ヘッダ、`冠数詞`、`名詞非接尾` / `形容詞ガル` の近似警告と `x-msime-pos` 退避
* `gboard_v2.txt` / `.expected.json`：4列形式（`ja-JP` / `en-US` 言語タグの `lang=` フラグ変換）、空 `shortcut` 行の警告スキップ
