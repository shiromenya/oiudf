# OIUDF 外部形式変換仕様書（Converters Specification）v0.3-draft

本仕様書は、既存のIME辞書フォーマットと OIUDF（`v0.3-draft`）との間で明示的な相互変換を行うコンバーターの仕様を定義する。

OIUDF パーサー本体は既存フォーマットを直接読み込まないため、文字コード変換・ヘッダ解析・品詞マッピング・エスケープ変換・情報欠落の警告はすべて本変換仕様に基づいてコンバーターが担う。

---

## 1. 対応フォーマットと対象外フォーマット

### `v0.3` 正式対応フォーマット

| 識別子 (`--from` / `--to`) | 対象IME | 標準文字コード | ヘッダ・コメント | 列構成（タブ区切り） |
| :--- | :--- | :--- | :--- | :--- |
| `mozc` | Mozc / Google 日本語入力 | UTF-8（BOM有無両対応） | `#` 始まりコメント | `reading \t word \t pos [\t comment]` |
| `msime` | Microsoft IME（テキスト辞書） | UTF-16LE（BOM付）または Shift_JIS (`cp932`) / UTF-8 | `!` 始まりヘッダ・コメント | `reading \t word \t pos [\t comment]` |
| `gboard` | Gboard（単語リスト `dictionary.txt`） | UTF-8 | `# Gboard Dictionary version:1` または `version:2` | v1: `shortcut \t word \t lang`<br>v2: `shortcut \t word \t lang \t pos` |

### `v0.3` 対象外フォーマット（Out of Scope）

以下のフォーマットは本バージョンの標準コンバーターの対象外とし、入力形式を自動推測して読み込むことは行わない（将来個別のコンバーター仕様として追加可能）：
* **ATOK**（`!!ATOK_TANGO_TEXT_HEADER_1`、UTF-16LE / Shift_JIS、5列目以降の自動置換・置換候補列を持つ形式）
* **SKK**（`;; okuri-ari entries.`、スラッシュ `/` 区切り、送り仮名ローマ字表記）
* **Rime**（`.dict.yaml`、YAMLヘッダ＋`text \t code \t weight \t stem`）
* **macOS 日本語IM 追加辞書**（カンマ区切り CSV 形式）
* **Meltype 独自辞書**（`userdict.txt` 等の4列目に分類を持つ独自TSV）

---

## 2. 情報欠落（Lossy Conversion）の扱い

既存形式と OIUDF の間で表現力に差がある項目については、以下の3モード（CLIの `--on-lossy` オプション等）を定義する。

1. **`preserve`（既定・推奨）**：
   * **インポート時（既存形式 → OIUDF）**：最も近い OIUDF 標準品詞へマッピングしたうえで、1対1で復元できない元品詞名や独自項目を `x-<format>-pos=<元品詞>` 等のベンダー拡張フラグに退避し、**他IME利用時の近似に関する警告**を出力する（同一形式への再エクスポート時は `x-<format>-pos` から完全復元できる）。変換不能な行（例：Gboard で `shortcut` が空の行）は警告を出してスキップする。
2. **`warn`**：
   * ベンダー拡張フラグ（`x-<format>-*`）を付与せず標準項目のみへ近似変換し、情報が落ちたすべての行について行番号付きの警告を出力する。
3. **`strict`**：
   * 1対1で変換できない品詞・変換不能なフィールド・文字数制限超過・コメント記号始まりの読み・改行置換などの情報欠落が1件でも発生した時点で、エラー終了（非ゼロ終了コード）する。

※なお、OIUDF のヘッダメタデータ（`#@name`, `#@license`, `#@source`, `#@updated` 等）は Mozc / MS-IME / Gboard の各既存形式には対応する格納欄がないため、既存形式へのエクスポート時には引き継がれない。また、コンバーターにおける Unicode NFC 正規化も `SPEC.md` に準じ `reading` のみに適用し、`word` の旧字（CJK 互換漢字等）は元のコードポイントを保持する。既存辞書の `reading`（Gboard の `shortcut` 含む）に ASCII 大文字（`A-Z`）が含まれる場合、インポート時に小文字（`a-z`）へ変換して lossy 警告を出力する（`--on-lossy strict` 時はエラー）。

---

## 3. Mozc / Google 日本語入力（`mozc`）変換仕様

### 読み込み規則（`mozc` → OIUDF）

* **文字コード**：UTF-8（先頭BOMがあれば除去）。改行は `CRLF` / `LF` を受理。
* **エスケープ**：Mozc TSV はバックスラッシュエスケープを持たないため、列内のリテラルな `\` はすべて OIUDF の `\\` として取り込む（顔文字 `\(^o^)/` も無損失で取り込める）。
* **列数**：2〜4列を受理（3列目省略時は `名詞`）。5列目（Mozcの内部拡張列等）が存在する場合は警告を出して5列目以降を無視する。

### Mozc 全品詞の完全対応表（全45種＋Google日本語入力・旧別名拡張）

出典：`google/mozc` `src/protocol/user_dictionary_storage.proto`（`UserDictionary::PosType`）および `src/dictionary/user_dictionary_util.cc` の品詞定義。

| Mozc / Google日本語入力 品詞名 | OIUDF `pos` | 追加 `flags` / 備考 | 1対1往復 |
| :--- | :--- | :--- | :---: |
| `名詞` | `noun` | | ○ |
| `短縮よみ` | `snippet` | | ○ |
| `サジェストのみ` | `noun` | `suggest_only` | ○ |
| `候補のみ`（Google日本語入力） | `noun` | `suggest_only`（`preserve` 時は `x-mozc-pos=候補のみ`） | △ |
| `抑制単語` | `noun` | `suppress` | ○ |
| `固有名詞` | `proper` | | ○ |
| `人名` | `proper:person` | | ○ |
| `姓` | `proper:person:surname` | | ○ |
| `名` | `proper:person:given` | | ○ |
| `組織` | `proper:org` | | ○ |
| `地名` | `proper:place` | | ○ |
| `名詞サ変` | `noun:sahen` | | ○ |
| `名詞形動` | `noun:adjectival` | | ○ |
| `数` | `noun:number` | | ○ |
| `アルファベット` | `noun` | 近似（警告＋`x-mozc-pos=アルファベット`） | △ |
| `記号` | `symbol` | | ○ |
| `顔文字` | `symbol:kaomoji` | | ○ |
| `副詞` | `adverb` | | ○ |
| `連体詞` | `prenominal` | | ○ |
| `接続詞` | `conjunction` | | ○ |
| `感動詞` | `interjection` | | ○ |
| `接頭語` | `prefix` | | ○ |
| `助数詞` | `suffix:counter` | | ○ |
| `接尾一般` | `suffix:general` | | ○ |
| `接尾人名` | `suffix:person` | | ○ |
| `接尾地名` | `suffix:place` | | ○ |
| `動詞ワ行五段` | `verb:godan:wa` | | ○ |
| `動詞カ行五段` | `verb:godan:ka` | | ○ |
| `動詞サ行五段` | `verb:godan:sa` | | ○ |
| `動詞タ行五段` | `verb:godan:ta` | | ○ |
| `動詞ナ行五段` | `verb:godan:na` | | ○ |
| `動詞マ行五段` | `verb:godan:ma` | | ○ |
| `動詞ラ行五段` | `verb:godan:ra` | | ○ |
| `動詞ガ行五段` | `verb:godan:ga` | | ○ |
| `動詞バ行五段` | `verb:godan:ba` | | ○ |
| `動詞ハ行四段` | `verb` | 文語活用（警告＋`x-mozc-pos=動詞ハ行四段`） | △ |
| `動詞一段` | `verb:ichidan` | | ○ |
| `動詞カ変` | `verb:kahen` | | ○ |
| `動詞サ変` | `verb:sahen` | | ○ |
| `動詞ザ変` | `verb:zuru` | | ○ |
| `動詞ラ変` | `verb` | 文語活用（警告＋`x-mozc-pos=動詞ラ変`） | △ |
| `形容詞` | `adjective` | | ○ |
| `終助詞` | `particle:sentence-ending` | | ○ |
| `句読点` | `symbol:punctuation` | | ○ |
| `独立語` | `interjection` | `感動詞` と統合（警告＋`x-mozc-pos=独立語`） | △ |
| `品詞なし` | `noun` | `名詞` と統合（警告＋`x-mozc-pos=品詞なし`） | △ |
| `副詞可能`（旧別名） | `noun:adverbial` | 近似（警告＋`x-mozc-pos=副詞可能`） | △ |
| `単漢字`（旧別名） | `noun` | `standalone_only`（警告＋`x-mozc-pos=単漢字`） | △ |

※表に存在しない未知の品詞文字列が出現した場合は、警告を出力し `noun`（`preserve` 時は `x-mozc-pos=<元文字列>` を付与）へフォールバックする。また、日本語固有の動詞品詞（`verb:godan:*`, `verb:ichidan`, `verb:sahen`, `verb:zuru`, `verb:kahen`）で `reading` の末尾が終止形語尾と一致しないエントリは警告を出して `noun`（＋`x-mozc-pos`）へ退避する。

### 書き出し規則（OIUDF → `mozc`）

1. `typo_correction=true` の行は Mozc に誤字辞書機能がないため、lossy 警告を出して出力をスキップする（`strict` ではエラー）。
2. `flags` に `suppress`（`true`）があれば品詞を `抑制単語` とし、なければ `suggest_only`（`true`）があれば `サジェストのみ` とする。`standalone_only`（`true`）がある場合は、通常の `名詞` 等として誤連接するのを防ぐため `短縮よみ` へ出力する（元の品詞が `snippet` 以外の場合は lossy 警告）。
3. 上記以外で `x-mozc-pos` が存在する場合はその品詞名を使用し、なければ `SPEC.md` 5章の解決順序（完全一致 → 右から `:` を削り親検索 → `名詞`）で Mozc 品詞へ写す（例：`verb:godan:ka-sokuon` → `動詞カ行五段`、`verb:godan:wa-uonbin` → `動詞ワ行五段`、`suffix` → `接尾一般`、`pronoun` → `名詞`）。`annotation` フラグは Mozc の4列目（`comment`）へ出力する。品詞の近似、および Mozc 形式で表現できないすべてのフラグ（`cost`・`lang`・`word_lang`・`tag`・`description`、使用されなかった `suggest_only`/`standalone_only`、および復元に使用された `x-mozc-pos` 以外のすべての `x-*` フラグ）の破棄が生じる場合は必ず lossy 警告を出力する（`--on-lossy strict` 時はエラー終了）。
4. Mozc TSV は行頭 `#` をコメント行とみなすため、`reading` が `#` で始まるエントリは取り込めない。該当行は lossy 警告を出して出力をスキップする（`strict` ではエラー）。
5. Mozc TSV はフィールド内改行・タブを表現できないため、`reading`, `word`, `annotation` に改行やタブが含まれる場合は警告（`strict` ではエラー）を出したうえで半角スペースに置換する。
6. Mozc 実装（`user_dictionary_util.cc` のフィールド長上限）に合わせ、`reading`, `word`, `annotation` のいずれかが UTF-8 で **300 バイト** を超えるエントリは警告を出してスキップする（`strict` ではエラー）。

---

## 4. Microsoft IME（`msime`）変換仕様

### 読み込み規則（`msime` → OIUDF）

* **文字コード**：明示指定（`utf-16le`, `cp932`, `utf-8`）、または `auto`（BOM `FF FE` なら UTF-16LE、BOM `EF BB BF` または妥当な UTF-8 なら UTF-8、それ以外は `cp932` としてデコード）。
* **ヘッダ・コメント**：行頭が `!` で始まる行（`!Microsoft IME Dictionary Tool` 等）および空行を無視する。

### MS-IME 品詞対応表

出典・対象範囲：Windows 10/11 MS-IME 辞書ツールの標準品詞、および `google/mozc` `src/data/user_pos/third_party_pos_map.def` のうちユーザー辞書で用いられる主要品詞を対象とする。上記以外の旧バージョン（Office IME 等）由来の内部品詞が出現した場合は、未知品詞として警告を出力し `noun`（`--on-lossy preserve` 時は `x-msime-pos=<元品詞>` 退避）で扱う。

| MS-IME 品詞名 | OIUDF `pos` | 追加 `flags` / 備考（△は警告＋`x-msime-pos` 退避） | 1対1往復 |
| :--- | :--- | :--- | :---: |
| `名詞` | `noun` | | ○ |
| `名詞非接尾` | `noun` | 接尾語非接続属性なし（△） | △ |
| `さ変名詞` / `サ変名詞` | `noun:sahen` | `サ変名詞` は△ | ○/△ |
| `さ変名詞非接尾` | `noun:sahen` | 接尾語非接続属性なし（△） | △ |
| `ざ変名詞` / `ざ変名詞非接尾` | `noun:sahen` | サ変へ近似（△） | △ |
| `形動名詞` / `形容動詞` | `noun:adjectival` | `形容動詞` は△ | ○/△ |
| `形動名詞非接尾` | `noun:adjectival` | 接尾語非接続属性なし（△） | △ |
| `さ変形動名詞` | `noun:sahen` | サ変・形動複合品詞を近似（△） | △ |
| `副詞的名詞` | `noun:adverbial` | | ○ |
| `代名詞` | `pronoun` | | ○ |
| `数詞` | `noun:number` | | ○ |
| `冠数詞` | `prefix:number` | | ○ |
| `単漢字` | `noun` | `standalone_only` フラグを付与（1文字語は `単漢字` へ1対1往復） | ○ |
| `固有名詞` / `その他固有名詞` / `その他の固有名詞` | `proper` | `その他*` は△ | ○/△ |
| `人名` | `proper:person` | | ○ |
| `姓` | `proper:person:surname` | | ○ |
| `名` | `proper:person:given` | | ○ |
| `地名` | `proper:place` | | ○ |
| `地名その他` | `proper:place` | `地名` へ統合（△） | △ |
| `組織` / `会社・団体` | `proper:org` | `会社・団体` は△ | ○/△ |
| `あわ行五段` / `ワ行五段` | `verb:godan:wa` | ※語幹登録時の補完は下記参照（`ワ行五段` は△） | ○/△ |
| `か行五段` / `カ行五段` | `verb:godan:ka` | 語尾 `く`（`カ行五段` は△） | ○/△ |
| `が行五段` / `ガ行五段` | `verb:godan:ga` | 語尾 `ぐ`（`ガ行五段` は△） | ○/△ |
| `さ行五段` / `サ行五段` | `verb:godan:sa` | 語尾 `す`（`サ行五段` は△） | ○/△ |
| `た行五段` / `タ行五段` | `verb:godan:ta` | 語尾 `つ`（`タ行五段` は△） | ○/△ |
| `な行五段` / `ナ行五段` | `verb:godan:na` | 語尾 `ぬ`（`ナ行五段` は△） | ○/△ |
| `ば行五段` / `バ行五段` | `verb:godan:ba` | 語尾 `ぶ`（`バ行五段` は△） | ○/△ |
| `ま行五段` / `マ行五段` | `verb:godan:ma` | 語尾 `む`（`マ行五段` は△） | ○/△ |
| `ら行五段` / `ラ行五段` | `verb:godan:ra` | 語尾 `る`（`ラ行五段` は△） | ○/△ |
| `一段動詞` | `verb:ichidan` | 語尾 `る` | ○ |
| `カ変動詞` / `か変動詞` | `verb:kahen` | `か変動詞` は△ | ○/△ |
| `サ変動詞` / `さ変動詞` | `verb:sahen` | `さ変動詞` は△ | ○/△ |
| `ザ変動詞` / `ざ変動詞` | `verb:zuru` | `ざ変動詞` は△ | ○/△ |
| `五段動詞` | `verb` | 活用行未特定（△） | △ |
| `形容詞` | `adjective` | 語尾 `い` | ○ |
| `形容詞ガル` | `adjective` | ガル接続属性なし（△） | △ |
| `形容詞ュウ` | `adjective` | ウ音便・文語属性なし（△） | △ |
| `形容動詞タル` | `noun:adjectival` | タル活用属性なし（△） | △ |
| `形容動詞ノ` | `noun:adjectival` | ノ接続属性なし（△） | △ |
| `副詞` | `adverb` | | ○ |
| `さ変副詞` | `adverb` | サ変接続属性なし（△） | △ |
| `連体詞` | `prenominal` | | ○ |
| `接続詞` | `conjunction` | | ○ |
| `感動詞` | `interjection` | | ○ |
| `独立語` | `interjection` | `感動詞` と統合（△） | △ |
| `その他自立語` | `noun` | `名詞` へ近似（△） | △ |
| `終助詞` | `particle:sentence-ending` | | ○ |
| `接頭語` | `prefix` | | ○ |
| `姓名接頭語` | `prefix:person` | | ○ |
| `地名接頭語` | `prefix:place` | | ○ |
| `接尾語` | `suffix:general` | | ○ |
| `丁寧接尾語` | `suffix:general` | 丁寧属性なし（△） | △ |
| `姓名接尾語` | `suffix:person` | | ○ |
| `地名接尾語` | `suffix:place` | | ○ |
| `助数詞` | `suffix:counter` | | ○ |
| `記号` | `symbol` | | ○ |
| `顔文字` | `symbol:kaomoji` | | ○ |
| `短縮よみ` | `snippet` | | ○ |
| `慣用句` | `snippet` | `短縮よみ` と統合（△） | △ |
| `抑制単語` | `noun` | `suppress` フラグを付与 | ○ |

※**語幹登録の補完と再エクスポート時の注意**：古い MS-IME 辞書等で五段・一段動詞が終止形ではなく語幹のみで記述されていた場合（`reading` と `word` の双方が終止形語尾で終わっていない場合）、コンバーターは終止形語尾（例：`ら行五段` なら `る`）を補完して警告を出力し、`--on-lossy preserve` 時は元の値を `x-msime-orig-reading` および `x-msime-orig-word` に記録する。なお、`export --to msime` による再エクスポート時は現代の MS-IME に合わせて終止形のまま出力され、元の語幹表記へは自動復元しない。

### 書き出し規則（OIUDF → `msime`）

* 文字コードは既定で **UTF-16LE（BOM付）＋ CRLF**（オプションで UTF-8 出力も可）、先頭に `!Microsoft IME Dictionary Tool` ヘッダを出力する。
* `typo_correction=true` の行は MS-IME に誤字辞書機能がないため lossy 警告を出してスキップする（`strict` ではエラー）。
* `suppress=true` の行は品詞を `抑制単語` として出力する。`suggest_only=true` は MS-IME に直接の品詞がないため `短縮よみ` へ近似して lossy 警告を出す。`standalone_only=true` は `pos == noun` かつ1文字の `word` であれば `単漢字`（1対1往復）、それ以外は `短縮よみ` へ近似して lossy 警告を出す。
* `annotation` フラグは MS-IME の4列目（コメント）へ出力する。MS-IME 形式で表現できないすべてのフラグ（`cost`・`lang`・`word_lang`・`tag`・`description`、復元に使用された `x-msime-pos` 以外のすべての `x-*` フラグ）の破棄、およびフィールド内改行・タブのスペース置換が生じた場合は必ず lossy 警告を出す（`strict` ではエラー）。
* MS-IME は行頭 `!` をヘッダ・コメント行とみなすため、`reading` が `!` で始まるエントリは lossy 警告を出して出力をスキップする（`strict` ではエラー）。
* MS-IME の文字数上限（読み最大 32 文字、語最大 60 文字）を超えるエントリは警告スキップする（`strict` ではエラー）。

---

## 5. Gboard（`gboard`）変換仕様

### 読み込み規則（`gboard` → OIUDF）

* **文字コード**：UTF-8（先頭BOMがあれば除去）。`#` で始まる行をコメントとして扱う。
* **ヘッダーバージョン検査**：最初の `# Gboard Dictionary version:<N>` 行を検査して列構成を決定する。
  * `version:1`：3列構成（`col1 = reading (shortcut)`, `col2 = word`, `col3 = lang`、`pos = noun`）。4列目が存在する場合は警告を出して無視する。
  * `version:2`：4列構成（`col1 = reading (shortcut)`, `col2 = word`, `col3 = lang`, `col4 = gboard_pos`）。
  * ヘッダーが存在しない場合、または未知のバージョン番号（例：`version:3`）の場合は警告を出力し（`strict` ではエラー）、`version:2` 相当として読み込む。
* **空の `shortcut`**：Gboard では `shortcut`（1列目）を空にして単語のみ登録できるが、OIUDF は `reading` 必須のため、`col1` が空の行は警告を出してスキップする。
* **言語タグ（`col3`）**：入力言語（`lang`）として取り込む。
  * **根拠**：Android の `UserDictionary.Words.LOCALE` および Gboard の単語リスト設定（「言語を選択」：`日本語` = `ja-JP`、`英語 (米国)` = `en-US`、`すべての言語` = 空文字列）は、どの入力言語キーボードがアクティブなときにそのショートカットを有効にするか（入力言語ロケール）を指定する列であるため。
  * 非空かつ妥当な BCP 47 タグは RFC 5646 に従って大文字小文字を正規化し、全行が同一の非空言語なら `#@lang` に集約、混在する場合は各行の `lang=<tag>` フラグに設定する。空文字列（全言語対象）は、`#@lang` を設定しない場合は `lang` 省略（実効 `*`）とし、`#@lang` がある場合は `lang=*` として扱う。

### Gboard 品詞（v2 第4列）対応表

| Gboard 品詞名 | OIUDF `pos` | 備考 | 1対1往復 |
| :--- | :--- | :--- | :---: |
| （空文字列 / 省略） | `noun` | | ○ |
| `名詞` | `noun` | | ○ |
| `人名` | `proper:person` | | ○ |
| `姓` | `proper:person:surname` | | ○ |
| `名` | `proper:person:given` | | ○ |
| `地名` | `proper:place` | | ○ |
| `団体` / `組織` | `proper:org` | `組織` は近似（警告＋`x-gboard-pos=組織`） | ○/△ |
| `固有名詞` | `proper` | | ○ |
| `動詞` | `verb` | 活用行情報なし | ○ |
| `形容詞` | `adjective` | | ○ |
| `形容動詞` | `noun:adjectival` | | ○ |
| `サ変名詞` | `noun:sahen` | | ○ |
| `副詞` | `adverb` | | ○ |
| `助数詞` | `suffix:counter` | | ○ |
| `接頭語` | `prefix` | | ○ |
| `接尾語` | `suffix:general` | | ○ |
| `丁寧接尾語` | `suffix:general` | 丁寧属性なし（△） | △ |
| `短縮よみ` | `snippet` | | ○ |
| `顔文字` | `symbol:kaomoji` | | ○ |
| `記号` | `symbol` | | ○ |

### 書き出し規則（OIUDF → `gboard`）

* 先頭に `# Gboard Dictionary version:2` を出力し、UTF-8（BOMなし）・LF で `reading \t word \t lang \t gboard_pos` の4列を出力する。3列目にはエントリの**実効 `lang`** を出力し、全言語対象（`*` または未指定）は空文字列 `""` に戻す。
* Gboard は行頭 `#` をコメント行とみなすため、`reading` が `#` で始まるエントリは lossy 警告を出して出力をスキップする（`strict` ではエラー）。
* `suppress=true` および `typo_correction=true` の行は Gboard に該当機能がないため lossy 警告を出して除外する（`strict` ではエラー）。`standalone_only=true` の行は `短縮よみ` へ近似して lossy 警告を出す。Gboard で表現できないすべてのフラグ（`cost`・`suggest_only`・`word_lang`・`tag`・`annotation`・`description`、および復元に使用された `x-gboard-pos` 以外のすべての `x-*` フラグ）の破棄、ならびにフィールド内改行・タブのスペース置換が生じた場合も必ず lossy 警告を出す（`strict` ではエラー）。
