# OIUDF v0.3-draft Conformance Test Suite

このディレクトリは、OIUDF `v0.3-draft` 正規パーサー実装および外部形式コンバーター実装の仕様準拠を検証する適合テストスイートです。

## ディレクトリ構成

### 1. `parser/` — 正規 OIUDF パーサー正常系・行警告テスト

各テストは入力 `NN_<name>.tsv` と期待出力 `NN_<name>.expected.json` のペアです。

| テスト | 検証内容 |
| :--- | :--- |
| `01_canonical_basic` | `#@oiudf 0.3-draft` の `0.3` 正規化および標準ディレクティブ（値内の `#` や前後空白トリム）、ASCII 階層品詞の保持、`annotation=` フラグ |
| `02_escapes_and_flags` | `\#`/`\n`/`\t`/`\r`/`\\`、前後空白保持、型付きフラグ（`suppress`, `suggest_only`, `cost`, `lang`, `tag`, `annotation`, `x-*`）、フラグ値内の `\,` エスケープ、`suppress` と他フラグ共存時の往復保持 |
| `03_dedup_and_validation_warnings` | `(reading, word, pos, effective_lang, word_lang)` 初出位置維持の後勝ち上書き、未定義エスケープ `\(^o^)/` や単独末尾 `\` の拒否、日本語品詞や `ja-JP`・`verb:godan` 第2階層止まり・未知細分類品詞（完全対応モード時）・語尾不整合の拒否、不正フラグ・5列行のスキップ |
| `04_bom_crlf_nfd` | UTF-8 BOM 除去、CRLF 正規化、Unicode NFD→NFC 正規化および正規化後の重複検出 |
| `05_requires_recommends_forward_compat` | `#@oiudf 0.4` / `#@oiudf-requires 0.3` / `#@oiudf-recommends 0.4` による互換フォールバックモード（未知標準ディレクティブ・未知標準フラグ・未知細分類品詞の警告付き処理とラウンドトリップ） |
| `06_compat_kanji_security_source` | `word` の CJK 互換漢字（`U+FA19` 神・`U+FA26` 都・`U+F9DC` 隆・`U+FA10` 塚）非NFC保持と新字共存、複数 `#@source` の配列保持・往復、禁止制御文字（ESC/BEL）および双方向制御文字（RLO/LRI）の警告スキップ |
| `07_lang_word_lang_tag_bcp47` | 入力言語 `lang`・単語言語 `word_lang`・全言語対象 `lang=*`、5つ組主キー共存、`tag` 複数指定と重複マージ、BCP 47 文法検証と大文字小文字正規化（`JA-jp`→`ja-JP` 等） |
| `08_english_reading_and_verb_rules` | 英語を含む `reading`（小文字 `a-z` のみ・`A-Z` 拒否）と `word`（大文字小文字・空白保持）、日本語固有動詞品詞（`verb:godan:*`/`ichidan`/`sahen`/`zuru`/`kahen`）での英字読み拒否と `noun:sahen`/`verb`/`proper`/`snippet` での許容 |
| `09_v03_annotation_description_standalone_typo` | `annotation=`・`description=`・`standalone_only`・`typo_correction` の正常系パースと往復、廃止された `noun:alphabet`/`noun:single-kanji`・5列行・空の `annotation=`/`description`・不正真偽値の行エラー拒否 |

### 2. `parser/errors/` — ファイル全体の拒否テスト

以下のファイルはすべて OIUDF パーサーが**ファイル全体のフォーマットエラー**として拒否しなければなりません。

* `err_01_missing_header.tsv`：`#@oiudf` ヘッダを持たない既存 TSV（Gboard 形式）
* `err_02_empty_without_header.tsv`：コメント行のみで `#@oiudf` が存在しないファイル
* `err_03_unsupported_major.tsv`：未対応メジャーバージョン（`#@oiudf 2.0`）
* `err_04_unsupported_draft_minor.tsv`：非互換の旧ドラフトバージョン（`#@oiudf 0.2`）
* `err_05_utf16le_rejected.bin`：UTF-16LE バイト列（OIUDF パーサーは UTF-8 のみ受理）
* `err_06_unknown_directive_strict.tsv`：`parser >= recommends`（完全対応モード）での未知標準ディレクティブ拒否
* `err_07_requires_too_high.tsv`：`parser < requires`（`#@oiudf-requires 0.4`）のバージョン拒否
* `err_08_invalid_requires_order.tsv`：`requires <= recommends <= oiudf` 違反の拒否
* `err_09_invalid_header_lang.tsv`：不正な BCP 47 言語タグ（`#@lang 123`）の拒否

### 3. `converters/` — 外部形式コンバーター（`CONVERTERS.md`）テスト

* `mozc_in.tsv` / `.expected.json`：リテラルの `\t`/`\n`/`\` を含む Mozc TSV、`助数詞` ⇔ `suffix:counter` 往復、`候補のみ` / `動詞ハ行四段` の近似警告と `x-mozc-pos` による無損失往復、`--on-lossy strict` の中断検証
* `msime_utf16le.txt` / `msime_in.expected.json`：UTF-16LE（BOM付）＋ `!` ヘッダ、`冠数詞`、`抑制単語` ⇔ `suppress` 往復、`名詞非接尾` / `形容詞ガル` / `さ変形動名詞` / `独立語` の近似警告と `x-msime-pos` 往復
* `gboard_v2.txt` / `.expected.json`：4列形式（`ja-JP` / `en-US` 言語タグの `lang=` フラグ変換）、空 `shortcut` 行の警告スキップ、`version:1` ヘッダでの4列目無視警告
* `tools/run_conformance.py` 内では、さらに `annotation` ⇔ 既存 `comment` 列の往復、`description`・`typo_correction`・`tag`・`x-*` 破棄時の `--on-lossy strict` エラー終了、MS-IME `単漢字` ⇔ `noun` + `standalone_only` 往復および Mozc/Gboard での `standalone_only` → `短縮よみ` フォールバックを検証しています。
