# 結果検証での受け渡しの書式

この文書は、結果検証の往復で、PM、econometrician、analysis-designer、data-analyst の間でやり取りする依頼と返答の形を定める。この文書を読むのは、PM、econometrician、analysis-designer、data-analyst である。この工程の目的と、守ること（結果を見たあとに根拠となる範囲を広げないこと、承認された計画書を変えないこと、収束の決まり）と、往復の進め方は `playbooks/flow.md` → 「結果検証」が、書類の形は `schemas/` の JSON Schema が定める。

この工程では、大きな書類はファイルの場所で渡し、受け手が Read で読む。依頼の中には載せない。

## 1. 結果の審査の依頼（PM から econometrician へ）

タイミング：各ラウンド。

```json
{
  "step": "results_review",
  "brief_path": "<OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "analysis_output_path": "<OUTPUT_DIR/analysis_output.json の絶対パス>",
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "lint_summary": "<lint_results.py の重要指摘の要約。無ければ「指摘なし」>",
  "reference_values_path": "<絶対パス。参照値があるときのみ>",
  "is_final_round": false
}
```

`is_final_round` には、`round_counter.py` が返す `at_cap` をそのまま写す。econometrician は、指摘書（AnalysisReview）を返す。形は `schemas/analysis-review.json` が定める。必ず直す指摘（`must_fix`）に付ける `fix_type` の五つの種類も、そこが定める。

## 2. 対応の依頼（PM から analysis-designer へ）

タイミング：各ラウンド。

```json
{
  "step": "respond_to_results_review",
  "review": { "...": "AnalysisReview 全体" },
  "analysis_output_path": "<OUTPUT_DIR/analysis_output.json の絶対パス>",
  "brief_path": "<OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "previous_cycle_dirs": ["<前のサイクルの作業フォルダの絶対パス。古い順に、すべてのサイクルの分。次のサイクルの結果検証でのみ>"],
  "is_final_round": false
}
```

次のサイクルの結果検証（`playbooks/flow.md` → 「次のサイクル」）では、依頼に、`previous_cycle_dirs` が入る。analysis-designer が、探索的な分析を加えるときに、タスクの名前を、前のサイクルのタスクと重ねないためである。

analysis-designer は、VerificationResponse を返す。形は `schemas/verification-response.json` が定める。VerificationResponse には、各指摘への対応と、探索的なタスクとして追加するものの仕様を載せる。

## 3. 修正の反映の依頼（PM から data-analyst へ）

タイミング：2. の返答を受け取ったあと、当てるべき対応（受け入れられた `must_fix`、探索的なタスクの追加、結果の確認で課長が指示した削除）があるときだけ。

```json
{
  "request_type": "revise_output",
  "analysis_output_path": "<OUTPUT_DIR/analysis_output.json の絶対パス>",
  "claim_downgrades": [ { "task_name": "...", "new_claim": "descriptive|correlation_only", "reason": "..." } ],
  "annotations": [ { "task_name": "...", "text": "<caution へ書き添える限界>" } ],
  "rerun_tasks": [ { "task_name": "<既存と同一>", "fix_type": "error_refix|robustness_run", "instruction": "..." } ],
  "added_tasks": [ { "...": "VerificationResponse.added_tasks の AnalysisTask 仕様をそのまま転記" } ],
  "delete_tasks": ["<結果の確認で課長が削除を指示した、探索的なタスクの task_name>"],
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "reference_values_path": "<絶対パス。参照値があるときのみ>"
}
```

該当する指示が無い欄は付けない。data-analyst は、再実行が要るタスクを data-scientist に頼み、指示された修正を当て、AnalysisOutput をまとめ直して同じ場所に保存する。PM には、保存先のパスと、更新後の要点を返す。修正の当て方の決まりは、`.claude/agents/data-analyst.md` が定める。

## 4. ラウンドの回数の記録

結果検証では、ラウンドの回数を、分析設計とは別のファイルに記録する（分析設計の記録を上書きしないため）。回数を数えるのは `round_counter.py` である。収束の判定は `playbooks/flow.md` → 「結果検証」が定める。ラウンドの上限は、案件を始めたときに `config.json` から案件フォルダに写した `verification_max_rounds` の値である（`playbooks/flow.md` → 「案件フォルダの作成」）。

| 操作 | タイミング |
|---|---|
| `init --phase verification --state-file <OUTPUT_DIR>/.verification_round_state.json` | 往復を始めるとき |
| `increment --state-file <同上>` | 各ラウンドの初め（1. の依頼の前） |
| `status --state-file <同上>` | 必要なとき |

## 5. 往復の前後の結果の照合

PM は、往復を始める前に一度、`check_result_lock.py` を動かす。そのあとも、data-analyst から修正の反映（revise_output）の返答が来るたびに動かす。この道具は、いまの結果を、承認された計画書と、往復を始める前に写しておいた結果とに突き合わせる。そして、結果の範囲が計画の範囲（`claim_ceiling`）を超えていないか、往復を始める前にあったタスクが残っているか、根拠となる範囲が広がっていないか、追加したタスクに `origin` の印が付いているか、などを確かめる。

```bash
bash "$LAYER_DIR/tools/run" check_result_lock.py \
  --baseline "$OUTPUT_DIR/.verification_baseline.json" \
  --current "$OUTPUT_DIR/analysis_output.json" \
  --brief "$OUTPUT_DIR/analysis_brief.json"
```

道具が 0 以外の終了番号で終わったときの扱いは、`CLAUDE.md` → 「動かすときの約束」のとおりである（止めて、道具が出した説明を課長に見せる）。

## 6. 保存先

| ファイル | 場所 |
|---|---|
| 往復を始める前の結果の写し | `<OUTPUT_DIR>/.verification_baseline.json` |
| ラウンド N の指摘書（AnalysisReview） | `<OUTPUT_DIR>/verification_review_r{N}.json` |
| ラウンド N の対応（VerificationResponse） | `<OUTPUT_DIR>/verification_response_r{N}.json` |
| ラウンドの回数の記録 | `<OUTPUT_DIR>/.verification_round_state.json` |
