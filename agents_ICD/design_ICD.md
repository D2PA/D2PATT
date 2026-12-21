# 分析設計での受け渡しの書式

この文書は、分析設計の往復で、PM、analysis-designer、econometrician、mayor の間でやり取りする依頼と返答の形を定める。この文書を読むのは、PM、analysis-designer、econometrician、mayor である。往復の進め方（ラウンドの数え方、収束の判定、最終ラウンドの決まり）は `playbooks/flow.md` → 「分析設計」が、書類の形は `schemas/` の JSON Schema が定める。

この工程では、計画書、要件のまとめ、データ検査の結果、列ごとの集計値を、中身ではなくファイルの場所で渡す。受け手は、そのファイルを Read で読む。econometrician の指摘書（AnalysisReview）、mayor の意見（MayorCheck）、analysis-designer の答え（DesignResponse）は、依頼の中にそのまま載せる。

計画を改訂するときは、analysis-designer は、計画書の全体ではなく、変更点の一覧を返す。

計画の確認で、課長が計画を退けたとき、または直すよう求めたときは、econometrician との往復を、続きから行う。mayor との往復も続きから行うかどうかは、PM が判断する（`playbooks/flow.md` → 「計画の承認の求め方」）。PM は、そのあいだの依頼（2.、3.、4.）のすべてに、課長の求めを、言い換えずに付ける（`kacho_request`）。

## 1. 初回設計の依頼（PM から analysis-designer へ）

タイミング：分析設計を始めるとき（ラウンドの回数を数える `round_counter.py` を初期化したあと）。

```json
{
  "step": "design",
  "tables_dir": "<表の CSV の保存場所。案件フォルダの input/tables の絶対パス>",
  "output_dir": "<OUTPUT_DIR の絶対パス>",
  "requirements_path": "<OUTPUT_DIR/requirements_summary.json の絶対パス>",
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "data_summary_path": "<OUTPUT_DIR/data_summary.json の絶対パス>",
  "research_candidates_path": "<OUTPUT_DIR/research_candidates.json の絶対パス。researcher に調査を依頼し、その結果が様式の検証に通った案件のみ>",
  "previous_cycle_dirs": ["<前のサイクルの作業フォルダの絶対パス。古い順に、すべてのサイクルの分。次のサイクルの設計でのみ>"],
  "next_cycle_candidates": ["<PM が最終確認で課長に示した、続けて調べられること。次のサイクルの設計でのみ>"],
  "kacho_request": "<課長が最終確認で挙げた、調べたいこと。言い換えずに書く。次のサイクルの設計で、課長が挙げたときのみ>",
  "validation_errors": "<validate_icd.py が出した説明を、そのまま書く。前に返した初版が、様式か、分析の表とタスクの対応の決まりから外れて、出し直してもらうときのみ>"
}
```

analysis-designer は、計画書の初版（AnalysisBrief。形は `schemas/analysis-brief.json` が定める）を返す。計画書の全体は、この返答にだけ載る。PM は、これを `<OUTPUT_DIR>/analysis_brief.json` に保存し、`validate_icd.py` で確かめる。通らなかったときは、PM は、同じ依頼に `validation_errors` を加えて、もう一度出す。analysis-designer は、保存された初版を Read で読み、説明に従って直した初版を、全体で返す。出し直しは、ラウンドに数えない（`playbooks/flow.md` → 「初回の設計」）。このあとの往復では、analysis-designer も、mayor も、econometrician も、このファイルを読む。分析の表の決め方（前処理で作る表と、タスクごとに読む表）と、派生列の書き方（分析が読む列には派生列の名前を書き、作り方は `rationale` の文に書く）は `.claude/agents/analysis-designer.md` が定める。

計画書には、仮説の一覧（`hypotheses`）も入る。analysis-designer は、考えた問いと仮説を、計画に入れなかったものも含めて、ここに書く。書き方は、`.claude/agents/analysis-designer.md` → 「仮説の一覧の書き方」が定める。

次のサイクルの設計（`playbooks/flow.md` → 「次のサイクル」）では、依頼に、`previous_cycle_dirs`、`next_cycle_candidates`、`kacho_request` が入る。前のサイクルの作業フォルダには、そのサイクルの計画書（`analysis_brief.json`）、結果（`analysis_output.json`）、報告書（`report_draft.md`）がある。analysis-designer は、これらを Read で読み、このサイクルの計画書を、新しく作る。進め方は、`.claude/agents/analysis-designer.md` → 「次のサイクルの設計」が定める。

### 1-1. 列ごとの集計値

列ごとの集計値（`data_summary.json`）は、初回の設計の前に、`summarize_data.py` が書く（`playbooks/flow.md` → 「列ごとの集計値の作成」）。analysis-designer と econometrician が読む。mayor への依頼には書かない。

```json
{
  "value_counts_max_levels": 20,
  "tables": [
    {
      "table": "<表の名前>",
      "n_rows": 500,
      "columns": {
        "<数値の列の名前>": {
          "count": 498,
          "missing": 2,
          "n_unique": 41,
          "numeric": { "mean": 37.1, "std": 7.4, "min": 22.0, "p25": 32.0, "median": 37.0, "p75": 42.0, "max": 58.0 }
        },
        "<値の種類が 20 以下の列の名前>": {
          "count": 500,
          "missing": 0,
          "n_unique": 3,
          "value_counts": { "<値 1>": 220, "<値 2>": 170, "<値 3>": 110 }
        },
        "<値の種類が 20 を超える、数値でない列の名前>": {
          "count": 500,
          "missing": 0,
          "n_unique": 80
        },
        "<個人情報にあたる列の名前>": { "not_summarized": "pii_column" },
        "<自由記述の列の名前>": { "not_summarized": "free_text_column" }
      }
    }
  ]
}
```

- 表ごとの集計値が、`tables` に並ぶ。`table` は表の名前、`n_rows` はその表の行数である。
- `count` は欠損でない値の件数、`missing` は欠損の数、`n_unique` は値の種類の数である。集計した列には、この三つが必ず入る。
- `numeric` は、数値の列にだけ入る。平均、標準偏差、最小、四分位、最大が入る。
- `value_counts` は、値ごとの件数である。値の種類が `value_counts_max_levels`（20）以下の列にだけ入る。数値の列でも、値の種類が 20 以下なら入る。
- 個人情報にあたる列（`pii_columns`）と、自由記述の列（`free_text_columns`）は、集計しない。`not_summarized` に、集計しない理由（`pii_column` または `free_text_column`）が入る。
- 列と列の関係（クロス集計、相関など）は、入らない。

## 2. 計画の審査の依頼（PM から econometrician へ）

タイミング：econometrician が読む各ラウンド。

```json
{
  "brief_path": "<OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "requirements_path": "<OUTPUT_DIR/requirements_summary.json の絶対パス>",
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "data_summary_path": "<OUTPUT_DIR/data_summary.json の絶対パス>",
  "previous_cycle_dirs": ["<前のサイクルの作業フォルダの絶対パス。古い順に、すべてのサイクルの分。次のサイクルの計画の審査でのみ>"],
  "previous_review": { "...": "前ラウンドの AnalysisReview 全体。2ラウンド目以降のみ" },
  "previous_changes": { "...": "前ラウンドの DesignResponse の changes 全体。2ラウンド目以降のみ" },
  "mayor_check": { "...": "mayor の直近の MayorCheck 全体。mayor がすでに計画を読んでいるときのみ" },
  "mayor_response": { "...": "その MayorCheck への DesignResponse 全体。analysis-designer が答えたときのみ" },
  "kacho_request": "<課長の求め。課長が計画を退けたあとの往復でのみ>",
  "is_final_round": false
}
```

`is_final_round` には、econometrician との往復について `round_counter.py` が返す `at_cap` を、そのまま写す。`previous_review` と `previous_changes` は、2 ラウンド目からは必ず付け、1 ラウンド目には付けない。`mayor_check` は、mayor がすでに計画を読んでいるときに付ける。`mayor_response` は、その意見に analysis-designer が答えたときに付ける。econometrician は、指摘書（AnalysisReview。形は `schemas/analysis-review.json` が定める）を返す。

## 3. 改訂の依頼（PM から analysis-designer へ）

タイミング：mayor が意見を返し、`action_required` が true だった回と、econometrician が指摘書を返した各ラウンド。

```json
{
  "step": "revise",
  "answer_to": "mayor",
  "brief_path": "<OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "mayor_check": { "...": "mayor の直近の MayorCheck 全体。mayor がすでに計画を読んでいるときのみ" },
  "review": { "...": "econometrician の直近の AnalysisReview 全体。econometrician がすでに計画を読んでいるときのみ" },
  "requirements_path": "<OUTPUT_DIR/requirements_summary.json の絶対パス>",
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "data_summary_path": "<OUTPUT_DIR/data_summary.json の絶対パス>",
  "previous_cycle_dirs": ["<前のサイクルの作業フォルダの絶対パス。古い順に、すべてのサイクルの分。次のサイクルの改訂でのみ>"],
  "kacho_request": "<課長の求め。課長が計画を退けたあとの往復でのみ>",
  "is_final_round": false
}
```

`answer_to` は、今回答える相手の役の名前（`mayor` または `econometrician`）である。`mayor` のときは `mayor_check` に、`econometrician` のときは `review` に答える。もう一方は、参考として付く。`is_final_round` には、答える相手との往復について `round_counter.py` が返す `at_cap` を、そのまま写す。

analysis-designer は、DesignResponse（形は `schemas/design-response.json` が定める）を返す。計画書の全体は返さない。返すのは、判定（`verdict`）、変更点の一覧（`changes`）、改訂の要旨（`revision_notes`）である。`verdict` は、econometrician との往復を終えるかどうかを表す。mayor に答えるときは、`continue` にする。mayor との往復を終えるかどうかは、mayor が決めるので、PM は、この値を使わない。

### 3-1. 変更点の一覧（changes）

`changes` に書ける操作は、次の四つだけである。該当する変更が無い欄は付けない。

```json
{
  "field_changes": [
    { "field": "policy_question", "new_value": "...", "reason": "..." }
  ],
  "task_changes": [
    { "task_name": "<既存タスクの名前>", "field": "method", "new_value": "...", "reason": "..." }
  ],
  "added_tasks": [
    { "task": { "...": "AnalysisTask 全体" }, "reason": "..." }
  ],
  "deleted_tasks": [
    { "task_name": "<既存タスクの名前>", "reason": "..." }
  ]
}
```

- 変更する場所は、名前で指す。タスクは `task_name` で、欄は欄の名前で指す。位置や番号では指さない。
- `reason` は、すべての変更に付ける。どの指摘への対応かが分かるように書く。
- タスクの名前を変える操作は無い。名前を変えるときは、削除と追加で書く。
- 仮説の一覧（`hypotheses`）を直すときは、`field_changes` に、直したあとの仮説の一覧の全体を書く。項目を一つずつ足したり、消したりする操作は無い。
- 変更が無いときは、`changes` の中身を空にする。econometrician に答えるラウンドでは、あわせて `verdict` を `done` にする。

### 3-2. 変更点の適用

PM は、受け取った `changes` を、econometrician への答えでは `<OUTPUT_DIR>/.design_changes_r<ラウンド番号>.json` に、mayor への答えでは `<OUTPUT_DIR>/.design_changes_mayor_r<回の番号>.json` に保存し、`apply_brief_changes.py` で計画書に当てる。PM は、計画書を直接書き換えない。

```bash
bash "$LAYER_DIR/tools/run" apply_brief_changes.py \
  --brief "$OUTPUT_DIR/analysis_brief.json" \
  --changes "$OUTPUT_DIR/.design_changes_r<ラウンド番号>.json"
```

道具が 0 以外の終了番号で終わったときの扱いは、`CLAUDE.md` → 「動かすときの約束」のとおりである。道具は、次のときに変更を当てずに終わり、理由を示す。

- 変更する場所のタスクや欄が無いとき
- 課長が決める欄を変えようとしているとき
- 同じ場所を二度変えようとしているとき
- 変更を当てたあとの計画書が、様式に合わないとき

## 4. 首長チェックの依頼（PM から mayor へ）

タイミング：mayor が読む各回。

```json
{
  "brief_path": "<OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "requirements_path": "<OUTPUT_DIR/requirements_summary.json の絶対パス>",
  "previous_cycle_dirs": ["<前のサイクルの作業フォルダの絶対パス。古い順に、すべてのサイクルの分。次のサイクルの首長チェックでのみ>"],
  "previous_check": { "...": "前の回の MayorCheck 全体。mayor の 2 回目以降のみ" },
  "previous_response": { "...": "前の回の MayorCheck への DesignResponse 全体。mayor の 2 回目以降で、analysis-designer が答えたときのみ" },
  "econometrician_review": { "...": "econometrician の直近の AnalysisReview 全体。econometrician がすでに計画を読んでいるときのみ" },
  "econometrician_response": { "...": "その AnalysisReview への DesignResponse 全体。同上" },
  "kacho_request": "<課長の求め。課長が計画を退けたあとの往復でのみ>",
  "is_final_round": false
}
```

`is_final_round` には、mayor との往復について `round_counter.py` が返す `at_cap` を、そのまま写す。mayor は、MayorCheck（形は `schemas/mayor-check.json` が定める）を返す。`action_required` が false のとき、PM は、mayor との往復を終える。true のとき、PM は、3. の依頼の形で、analysis-designer に答えを求める。往復の進め方は、`playbooks/flow.md` → 「分析設計」が定める。

## 5. 案件フォルダに残るファイル

| ファイル | 書く役 | 読む役 |
|---|---|---|
| `requirements_summary.json` | PM（要件整理で保存する） | analysis-designer、econometrician、mayor |
| `data_audit.json` | PM（要件整理で保存する） | analysis-designer、econometrician |
| `data_summary.json` | `summarize_data.py`（PM が、初回の設計の前に動かす） | analysis-designer、econometrician |
| `analysis_brief.json` | 初版は PM が保存する。そのあとは `apply_brief_changes.py` だけが書き換える | analysis-designer、econometrician、mayor、あとの工程 |
| `.design_changes_*.json` | PM（受け取ったときに保存する。`*` には、econometrician への答えでは `r<ラウンド番号>`、mayor への答えでは `mayor_r<回の番号>`、列名の解決では `columns` が入る） | `apply_brief_changes.py`。改訂の記録としても残す |
| `design_review_r{N}.json` | PM（ラウンド N の指摘書（AnalysisReview）を受け取ったときに保存する） | 分析を終えたあとに、設計への指摘をたどるための記録として残す |
| `design_review_mayor_r{N}.json` | PM（mayor の N 回目の意見（MayorCheck）を受け取ったときに保存する） | 同上 |

計画書を書き換えるのは、`apply_brief_changes.py` だけである。計画の確認で承認されたあとは、計画書を変えない（`playbooks/flow.md` が定める）。
