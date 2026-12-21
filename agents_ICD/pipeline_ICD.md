# データ監査・前処理・分析実行での受け渡しの書式

この文書は、データ監査、前処理、分析実行の三つの段階で、PM、data-analyst、data-scientist の間でやり取りする依頼と返答の形を定める。この文書を読むのは、PM、data-analyst、data-scientist である。

この文書が定めるのは、どのやり取りで、どの書類を、何を添えて渡すかだけである。役の分担と、どの役がどの役に依頼するかは `CLAUDE.md` → 「体制」が、データの扱いの制約は `CLAUDE.md` → 「守るべき制約」が、手順の進め方（いつ、どの順で行うか）は `playbooks/flow.md` が、書類そのものの形は `schemas/` の JSON Schema が定める。

## 1. データ監査（要件整理の中で、要件の確認の前に行う）

データ監査の依頼は、課長の宣言を記録した `security_concern` が true（懸念ありとして扱う）の案件でだけ出す（宣言と、それによる手順の分かれ方は `playbooks/flow.md` → 「要件整理」が定める）。false（懸念なし）の案件では、この依頼を出さない。代わりに、PM が `profile_data.py` を動かして、同じ形のデータ検査の結果（DataAuditResult）を得る。どちらの場合も、PM はデータ検査の結果を `$OUTPUT_DIR/data_audit.json` に保存し、このあとの依頼（2-1 と 3-1）には、このファイルの場所を渡す。

### 1-1. 監査の依頼（PM から data-analyst へ）

```json
{
  "request_type": "data_audit",
  "csv_paths": ["<表の CSV の絶対パス。案件フォルダの input/tables/ 配下。すべての表を並べる>"]
}
```

### 1-2. 監査の実行依頼（data-analyst から data-scientist へ）

4 節のマーカー規約で渡す。表が複数あるときも、data-analyst は、依頼を一度だけ出し、`CSV_PATH` の行を、表ごとに一つずつ書く。

```
TASK_JSON: "data_audit"
CSV_PATH: <表の CSV の絶対パス>
CSV_PATH: <ほかの表の CSV の絶対パス（表が複数あるとき）>
OUTPUT_DIR: <いまのサイクルの作業フォルダの絶対パス>
```

### 1-3. 監査の結果（data-scientist から data-analyst へ）

```
AUDIT_JSON: {
  "tables": [
    {
      "table": "生徒アンケート",
      "n_rows": 195,
      "n_cols": 42,
      "columns": ["学校名", "学年", "性別", "定住意向", "..."],
      "missing_counts": {"定住意向": 3, "自由記述": 18},
      "duplicate_rows": 0,
      "quality_issues": [
        "列『生徒ID』は個人識別子の可能性あり（文字列型・ユニーク率高）",
        "列『住所』は個人情報の可能性あり"
      ]
    }
  ]
}
```

形は `schemas/analysis-output.json` → `$defs/DataAuditResult` が定める。data-scientist は、表ごとの結果を `tables` に並べ、`table` に、表の名前（表の CSV のファイル名から `.csv` を除いたもの）を書く。`quality_issues` の指摘は、構造の情報と集計値から行う（語の意味は `rules/security.md` → 「用語」）。

### 1-4. 監査の結果の返答（data-analyst から PM へ）

data-analyst は、AUDIT_JSON の中身（データ監査の結果）を、そのまま PM に返す。PM は、これを要件の確認で課長に示し、`$OUTPUT_DIR/data_audit.json` に保存する。

## 2. 前処理（分析設計が収束したあと、計画の確認の前に行う）

前処理では、計画書に書かれた分析の表を、表の CSV から一度だけ作り、`<OUTPUT_DIR>/analysis_tables/<分析の表の名前>.csv` に保存する。分析のタスクは、それぞれ、計画書で決めた一つの分析の表を読む（前処理、派生列、分析の表の意味は `rules/data-processing.md` の冒頭が定める）。依頼を受けた data-analyst が進める手順の順序と、その理由は、`.claude/agents/data-analyst.md` が定める。

### 2-1. 前処理の依頼（PM から data-analyst へ）

```json
{
  "request_type": "preprocess",
  "brief_path": "<OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "external_merges": [ "外部データを結合するときのみ" ],
  "external_references": [ "参照値を抽出するときのみ" ]
}
```

- `brief_path` は、計画書（`analysis_brief.json`）の場所である。data-analyst は、このファイルを Read で読む。`check_survival.py` も、`--brief` で同じファイルを読む。
- `data_audit_path` は、毎回付ける。data-analyst は、呼ばれるたびに新しく起動するので、データ検査の結果を持っていない。このファイルを Read で読み、分析の表ごとに、どの変数が派生列かを見分ける（見分け方は、`.claude/agents/data-analyst.md` が定める）。
- `external_merges` は外部データを結合するときだけ、`external_references` は参照値を取り出すときだけ付ける。形と組み立て方は `playbooks/external_data.md` が定める。

### 2-2. 前処理の実行依頼（data-analyst から data-scientist へ）

4 節のマーカー規約で渡す。

```
TASK_JSON: {
  "type": "preprocess",
  "analysis_tables": [
    {
      "name": "<分析の表の名前>",
      "sources": ["<もとにする表の名前>"],
      "how": "<作り方。計画書の文をそのまま>",
      "derived_columns": [ { "name": "<作る列の名前>", "description": "<作り方の説明>" } ],
      "external_merges": [ "2-1 で受け取ったもののうち、この分析の表に結合するもの（あるときのみ）" ],
      "output_path": "<OUTPUT_DIR/derived_tables/<分析の表の名前>.csv の絶対パス>"
    }
  ]
}
CSV_PATH: <もとにする表の CSV の絶対パス>
CSV_PATH: <ほかのもとにする表の CSV の絶対パス（もとにする表が複数あるとき）>
OUTPUT_DIR: <いまのサイクルの作業フォルダの絶対パス>
```

data-analyst は、分析の表のもとにする表の CSV を、`CSV_PATH` の行に、一つの表につき 1 行ずつ書く。二つの分析の表が同じ表をもとにするときも、その表の行は 1 行だけにする。表の CSV は、計画書の `tables_dir` の中にある「<表の名前>.csv」である。分析の表の作り方の決まりは、`rules/data-processing.md` → 「分析の表の作り方」が定める。どの変数を派生列にするかと、`description` に何を写すかは、`.claude/agents/data-analyst.md` が定める。

### 2-3. 前処理の結果（data-scientist から data-analyst へ）

```
PREPROCESS_JSON: {
  "tables": [
    {
      "name": "<分析の表の名前>",
      "output_path": "<derived_tables/<分析の表の名前>.csv の絶対パス>",
      "columns": ["<表を作り、派生列を加え、外部データを結合したあとの、すべての列名>"],
      "n_rows": 195
    }
  ],
  "reference_values_path": "<reference_values.json の絶対パス。参照値を抽出したときのみ>"
}
```

- `columns` は、分析の表ごとに、表を作り、派生列を加え、外部データを結合したあとの、すべての列名である。名前を付け替えた外部データの列も含む。
- `reference_values_path` は、依頼に `external_references` があったときだけ返す。参照値のファイルの形は `schemas/reference-values.json` が定める。
- 結合できた行の割合は、この返答に書かない。割合のもとになる数は、`check_survival.py` が `non_null_count`（欠損でない値の数）として数える。

### 2-4. 前処理の結果の返答（data-analyst から PM へ）

```json
{
  "analysis_tables_dir": "<OUTPUT_DIR/analysis_tables の絶対パス>",
  "survival_result": {
    "overall_status": "has_degenerate",
    "tables": [ { "table": "回答_年度別", "n_rows": 412 } ],
    "results": [
      { "table": "回答_年度別", "variable": "年代区分", "status": "degenerate", "distinct_non_null_count": 1, "non_null_count": 412, "missing_in": [] },
      { "table": "回答_年度別", "variable": "定住意向", "status": "ok", "distinct_non_null_count": 4, "non_null_count": 410, "missing_in": [] }
    ]
  },
  "reference_values_path": "<絶対パス。参照値を抽出したときのみ>"
}
```

- `results` の各項目の `status` は、次の三つのどれかである。
  - `ok`：分析に使える。
  - `degenerate`：列はあるが、欠損を除いた値の種類が 2 未満で、分析に使えない。
  - `not_found`：列が見つからない。
- `overall_status` は、次の三つのどれかである。
  - `all_usable`：すべての変数が `ok` である。
  - `needs_resolution`：`not_found` があり、`degenerate` は無い。
  - `has_degenerate`：`degenerate` が一つ以上ある。
- `tables` には、分析の表ごとの行数が入る。`not_found` がある分析の表では、その表の列名の一覧（`columns`）も入る。
- `missing_in` は、もとにする表を縦につないだ分析の表（`元の表` の列がある表）の変数にだけ入る。`missing_in` には、その変数の値がすべて欠けている、もとにする表の名前が入る（どのもとにする表にも値があれば、空の配列）。`check_survival.py` は、`missing_in` があっても、状態（`status`）を変えない。
- 返すのは、構造の情報と集計値（列名、件数、状態）だけである（語の意味は `rules/security.md` → 「用語」）。

PM は、`survival_result` を計画の確認で課長に示す。`needs_resolution` のときは、示す前に、列名の解決を行う（`playbooks/flow.md` → 「前処理」の「列名の解決」）。

## 3. 分析実行（計画の確認で承認されたあと、結果の確認の前に行う）

### 3-1. 実行の依頼（PM から data-analyst へ）

```json
{
  "request_type": "execute",
  "brief_path": "<OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "reference_values_path": "<絶対パス。前処理で返っていたときのみ>"
}
```

- `brief_path` は、前処理と同じ計画書の場所である。この計画書は、計画の確認で承認されたものである。列名の解決を行ったときは、解決を反映したあとのファイルになっている。
- `data_audit_path` は、毎回付ける。data-analyst は、自分ではデータ監査をしていないので、このファイルを Read で読み、AnalysisOutput の `data_audit` 欄にそのまま写す。
- `reference_values_path` は、前処理の結果の返答（2-4）にあったときだけ付ける。

### 3-2. タスクごとの実行依頼（data-analyst から data-scientist へ）

計画書のタスクを一つずつ、4 節のマーカー規約で渡す。

```
TASK_JSON: { "...": "AnalysisTask 一件（brief.tasks の要素をそのまま）" }
CSV_PATH: <OUTPUT_DIR/analysis_tables/<そのタスクの analysis_table>.csv の絶対パス>
OUTPUT_DIR: <いまのサイクルの作業フォルダの絶対パス>
REFERENCE_VALUES: <reference_values.json の絶対パス。そのタスクの external_refs が空でないときのみ>
```

### 3-3. タスクの結果（data-scientist から data-analyst へ）

```
RESULT_JSON: { "task_name": "...", "method": "...", "...": "..." }
```

形は `schemas/analysis-output.json` → `$defs/SingleAnalysisResult` が定める。`task_name` には、依頼されたタスクの名前（`AnalysisTask.name`）を、一字も変えずに書く。

### 3-4. 分析結果の返答（data-analyst から PM へ）

data-analyst は、すべてのタスクの結果を AnalysisOutput（形は `schemas/analysis-output.json` が定める）にまとめ、`<OUTPUT_DIR>/analysis_output.json` に保存する（あとの工程の道具は、このファイルを読む）。`data_audit` 欄には、3-1 で受け取ったファイルの中身をそのまま写す。`analysis_tables` 欄には、計画書の分析の表（`analysis_tables`）を、そのまま写す。実行できなかったタスクは、`skipped_tasks` に理由を書く。

PM には、保存先のパスと、次の要点を返す。JSON の全体は返さない。

- 各タスクの発見（`key_finding`）を平易に書いた文と、結果が根拠となる範囲（`causation_claim`）
- 実行できなかったタスク（`skipped_tasks`）
- 重大な指摘があるかどうか（`has_critical_issues`）

## 4. マーカー規約（data-analyst と data-scientist の間）

data-analyst と data-scientist の間のやり取りは、JSON の書類ではなく、文の中に印（マーカー）を付けて行う。マーカーは、`TASK_JSON:` のように、行の初めに置く決まった名前である。

### 4-1. 入力（data-analyst から data-scientist へ）

| マーカー | 中身 | 出どころ |
|---|---|---|
| `TASK_JSON` | タスクの指定。形はタスクの種類で変わる（4-2） | データ監査は決まった文字列。前処理は 2-2 のとおり。分析は計画書のタスク一件（`brief.tasks` の要素） |
| `CSV_PATH` | 読む CSV の絶対パス（4-2）。データ監査と前処理では、読む表ごとに 1 行ずつ書く | データ監査は、PM の依頼（1-1）の `csv_paths`。前処理は、計画書の `tables_dir` の中の「<表の名前>.csv」（2-2）。分析は、`analysis_tables` の中の、そのタスクの分析の表（3-2） |
| `OUTPUT_DIR` | いまのサイクルの作業フォルダ（1 サイクル目は、案件フォルダの `output/cycles/cycle_1`）の絶対パス | PM が調べて渡す |
| `REFERENCE_VALUES` | 参照値のファイルの絶対パス。付けないこともある | 前処理の結果の返答（2-4）の `reference_values_path`。そのタスクの `external_refs` が空でないときだけ付ける |

### 4-2. タスクの種類と CSV_PATH

| タスクの種類 | TASK_JSON | CSV_PATH |
|---|---|---|
| データ監査 | 文字列 `"data_audit"` | すべての表の CSV（マスキングの前） |
| 前処理 | 2-2 の JSON | 分析の表のもとにする表の CSV（マスキングの前） |
| 分析 | AnalysisTask 一件 | そのタスクの分析の表（`analysis_tables/<分析の表の名前>.csv`） |

データ監査と前処理だけは、表の CSV を読む。この時点では、分析の表がまだ無いためである（分析の表と派生列は、前処理で、表の CSV から作る）。どの種類のタスクでも、返すのは構造の情報と集計値に限る（語の意味は `rules/security.md` → 「用語」）。

### 4-3. 出力（data-scientist から data-analyst へ）

data-scientist は、返答のいちばん最後の行を、次のどれかのマーカーで始める。

| マーカー | 使う場面 | 形 |
|---|---|---|
| `AUDIT_JSON` | データ監査 | `schemas/analysis-output.json` → `$defs/DataAuditResult` |
| `PREPROCESS_JSON` | 前処理 | 2-3 のとおり |
| `RESULT_JSON` | 分析 | `schemas/analysis-output.json` → `$defs/SingleAnalysisResult` |

## 5. 様式の検証

PM は、課長に示す書類が様式どおりかを、示す前に `validate_icd.py` で確かめる。この文書の範囲で対象になるのは、計画の確認で示す計画書（analysis-brief）と、結果の確認で示す分析結果（analysis-output）である。

```bash
bash "$LAYER_DIR/tools/run" validate_icd.py \
  analysis-output "<OUTPUT_DIR>/analysis_output.json"
```
