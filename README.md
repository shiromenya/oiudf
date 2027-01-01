# Open IME User Dictionary Format (OIUDF)

> **Status: `v0.1-draft` (RFC / 試験公開中)**  
> 本リポジトリは、新興IMEおよび既存IME間でユーザー辞書を低コストに移行・配布・同期するための共通フォーマット案（Draft）です。`v1.0` 正式策定に向けて、IME開発者およびユーザーからのフィードバックを募集しています。

## 概要

OIUDF は、既存の TSV ユーザー辞書（Mozc 形式など）との高い上位互換性を保ちながら、以下の要件をシンプルに満たすための宣言的フォーマットです。

* **既存 TSV との上位互換**：Mozc 形式などの標準的な TSV 辞書を無変更でそのまま読み込める。
* **階層品詞と段階的フォールバック**：`固有名詞:人名:姓` のようにコロン区切りで記述し、未対応の細分類は右から削って安全にフォールバック。
* **拡張性と安全性**：`#@` ディレクティブによるメタデータ、`flags` 列による制御ヒント（`suppress`, `suggest_only`, `priority=*`）、`x-<vendor>-` によるベンダー独自拡張。

*English Summary: OIUDF (Open IME User Dictionary Format) is an open, TSV-based declarative user dictionary format designed for interoperability across modern and legacy Japanese IMEs, featuring hierarchical POS fallback, comment-safe `#@` directives, and vendor-prefixed extensions.*

## クイック例

```tsv
#@oiudf 0.1
#@name 共通ユーザー辞書サンプル
#@license CC0-1.0
#@updated 2027-01-01

めるたいぷ	Meltype	固有名詞	新興IME
やまさき	山崎	固有名詞:人名:姓
ぐぐる	ググる	動詞:五段:ラ行	検索する
あいさつ	お世話になっております。\nよろしくお願いいたします。	短縮よみ
ごへんかん	誤変換候補	名詞		suppress
てすと	Test	名詞		x-meltype-lang=en,priority=high
```

## リポジトリ構成

* [`SPEC.md`](./SPEC.md) — OIUDF v0.1-draft 仕様書本体
* [`examples/`](./examples/) — 実用サンプル辞書（OIUDF 形式・Mozc 互換形式）
* [`conformance/`](./conformance/) — パーサー実装向けの適合テストスイート（入力 `.tsv` と期待出力 `.expected.json` のペア）
* [`tools/oiudf.py`](./tools/oiudf.py) — Python 3 標準ライブラリのみで動作する参照パーサー・バリデーター・Mozc 互換変換 CLI
* [`tools/run_conformance.py`](./tools/run_conformance.py) — 適合テストランナー

## 参照ツール（CLI）の使い方

Python 3.10+ があれば外部パッケージ不要で試せます。

```bash
# 適合テストスイートの実行
python tools/run_conformance.py

# OIUDF / Mozc TSV をパースして JSON として確認
python tools/oiudf.py parse examples/basic.tsv

# 構文・警告チェック（バリデーション）
python tools/oiudf.py validate examples/basic.tsv

# 既存の Mozc TSV を OIUDF 形式へ正規化変換
python tools/oiudf.py normalize examples/mozc_compat.tsv -o out.oiudf.tsv

# OIUDF を既存の Mozc 互換 TSV（4列以下・単一品詞）へ変換
python tools/oiudf.py to-mozc examples/basic.tsv -o out.mozc.tsv
```

## フィードバック・議論（RFC）

仕様に対するご意見・改善提案は [GitHub Discussions](https://github.com/shiromenya/oiudf/discussions) または [Issues](https://github.com/shiromenya/oiudf/issues) へお寄せください。特に以下の論点について IME 開発者の知見を募集しています。

1. **五段動詞の活用行**：第3階層（`動詞:五段:ラ行` 等）の明示と、`reading` 末尾からの自動推定のバランスは妥当か。
2. **既存 IME とのマッピング**：Mozc・MS-IME・ATOK・macOS 日本語 IM・SKK 等との品詞エイリアスや変換仕様に不足はないか。
3. **独自拡張（`x-<vendor>-`）**：各 IME で保存したいメタデータやフラグが現行構文で無理なく表現できるか。

## ライセンス

本リポジトリ内の仕様書・テストデータ・参照ツールはすべて **CC0 1.0 Universal** で提供されます。OSS・プロプライエタリを問わず、あらゆる IME やツールで自由に採用・改変できます。詳細は [`LICENSE`](./LICENSE) を参照してください。
