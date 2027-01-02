# Open IME User Dictionary Format (OIUDF)

> **Status: `v0.3-draft` (RFC / 試験公開中)**  
> 本リポジトリは、IME間でユーザー辞書を曖昧さなく移行・配布・交換するための共通正規フォーマット（Draft）です。`v1.0` 正式策定に向けて、IME開発者およびユーザーからのフィードバックを募集しています。

## 概要

OIUDF `v0.3-draft` は、**単一の厳格な正規形式（Canonical Format・最大4列）**と**既存IME形式との明示的な変換器（Converters）**を分離した設計を採用しています。

* **曖昧さゼロの正規形式**：`#@oiudf 0.3` ヘッダ必須、UTF-8・LF 統一、最大4列（`reading`, `word`, `pos`, `flags`）、厳格なエスケープ規則により他形式のTSVを誤読しない。
* **機械可読な ASCII 階層品詞**：`proper:person:surname`、`verb:godan:ra`、`suffix:counter`、`snippet` などの階層識別子を採用し、言語タグ（`#@lang` / `lang=` / `word_lang=`）により日英混在・多言語エントリにも対応。
* **型付きフラグと数値コスト**：`suppress`、`suggest_only`、`standalone_only`、`typo_correction`、`cost=0..10000`、`lang`、`word_lang`、`tag`（複数可）、`annotation`（短い注釈）、`description`（長い説明）、および `x-<vendor>-*` 独自拡張。
* **独立した既存形式コンバーター**：Mozc（Google日本語入力）・MS-IME・Gboard との完全な品詞対応表および情報欠落の退避（`x-<format>-pos`）・警告機構を別仕様として定義。

*English Summary: OIUDF (Open IME User Dictionary Format) defines a strict, UTF-8, max-4-column TSV canonical user dictionary format (`#@oiudf 0.3`) with ASCII hierarchical POS identifiers, typed flags (`suppress`, `suggest_only`, `standalone_only`, `typo_correction`, numeric `cost=0..10000`, BCP 47 `lang`/`word_lang`, `tag`, `annotation`, `description`, and `x-<vendor>-*`), paired with explicit, loss-aware converters for Mozc, MS-IME, and Gboard.*

## クイック例

```tsv
#@oiudf 0.3
#@id com.example.common-sample
#@name 共通ユーザー辞書サンプル
#@version 0.3.0
#@lang ja-JP
#@license CC0-1.0
#@updated 2027-01-02

めるたいぷ	Meltype	proper
github	GitHub	proper
vscode	VS Code	proper
;ty	ありがとうございます。	snippet
やまさき	山崎	proper:person:surname	annotation=山﨑と区別
はな	花	noun	description=種子植物が成長し、茎の先や枝につける生殖器官。
あし	蘆	noun	standalone_only
ぐぐる	ググる	verb:godan:ra
push	push	noun:sahen	word_lang=en-US
にやりーいこーる	≒	symbol	typo_correction
ごへんかん	誤変換候補	noun	suppress
ぷろぐらむ	プログラム	noun	cost=2000
てすと	Test	noun	cost=3000,word_lang=en-US,tag=dev,x-meltype-candidates=Test\,TEST
```

## リポジトリ構成

* [`SPEC.md`](./SPEC.md) — OIUDF `v0.3-draft` 正規形式仕様書
* [`CONVERTERS.md`](./CONVERTERS.md) — 既存IME形式（Mozc / MS-IME / Gboard）相互変換仕様書
* [`examples/`](./examples/) — サンプル辞書（正規 OIUDF・Mozc・Gboard）および最小リーダー実装（[`minimal_reader.py`](./examples/minimal_reader.py)）
* [`conformance/`](./conformance/) — 適合テストスイート（`parser/` 正規パーサー検証用、`converters/` 変換器検証用）
* [`tools/oiudf.py`](./tools/oiudf.py) — OIUDF 正規パーサー・バリデーター・正規フォーマッター CLI（外部依存なし）
* [`tools/convert.py`](./tools/convert.py) — Mozc / MS-IME / Gboard 相互変換 CLI（外部依存なし）
* [`tools/run_conformance.py`](./tools/run_conformance.py) — 適合テストランナー

## 参照ツール（CLI）の使い方

Python 3.10+ 標準ライブラリのみで動作します。

```bash
# 適合テストスイート（正規パーサー＋コンバーター）の全件実行
python tools/run_conformance.py

# OIUDF ファイルのパース（JSON出力）・検証・正規形フォーマット
python tools/oiudf.py parse examples/basic.oiudf.tsv
python tools/oiudf.py validate examples/basic.oiudf.tsv
python tools/oiudf.py format examples/basic.oiudf.tsv -o formatted.oiudf.tsv

# 既存形式（mozc / msime / gboard）から OIUDF へのインポート変換
python tools/convert.py import --from mozc examples/mozc_sample.tsv -o out.oiudf.tsv
python tools/convert.py import --from gboard examples/gboard_sample.txt -o out.oiudf.tsv

# OIUDF から既存形式へのエクスポート変換（--report で構造化 JSON 損失レポートを出力）
python tools/convert.py export --to mozc examples/basic.oiudf.tsv --report report.json -o out.mozc.tsv
python tools/convert.py export --to gboard examples/basic.oiudf.tsv -o out.gboard.txt

# 最小リーダー実装サンプル（約85行）の実行
python examples/minimal_reader.py examples/basic.oiudf.tsv
```

## フィードバック・議論（RFC）

仕様に対するご意見・改善提案は [GitHub Discussions](https://github.com/shiromenya/oiudf/discussions) または [Issues](https://github.com/shiromenya/oiudf/issues) へお寄せください。

## ライセンス

本リポジトリ内の仕様書・テストデータ・参照ツールはすべて **CC0 1.0 Universal** で提供されます。詳細は [`LICENSE`](./LICENSE) を参照してください。
