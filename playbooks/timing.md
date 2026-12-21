# 計測の対応表

この文書は、案件の計測（`phase_timer.py`）を打つ時点の対応表と、打ち漏れを確かめるための表であり、参照用の文書である。この文書を読むのは、PM である。

計測は、失敗しても工程を止めない。呼び出しが失敗しても、終了番号にかかわらず先へ進む。`round_counter.py` と `mask_pii.py` の失敗をなかったことにしない決まりとは、扱いが違う。計測は、分析の正しさに影響しないためである。

## 1. 計測の打ち方

- `start` と `end` に付ける工程の名前は、`requirements`、`research`、`design`、`preprocess`、`execution`、`verification`、`report` である。
- 各工程では、`start` と `end` の両方を打つ。いちばん打ち漏れやすいのは、ゲートの直後に工程を始めるときの `start` である。計画の確認の直後の `execution` の `start` と、結果の確認の直後の `report` の `start` がこれにあたる。この二つのゲートでは、承認を受けたら、`gate-close` を打ったあとの最初の行動として、`execution` と `report` の `start` を、それぞれ打つ。同じように、data-analyst が返した時点で（結果の確認で示す前に）、`execution` の `end` を打つ。ゲートで課長が考える時間が、分析実行の時間に入らないようにするためである。
- 分析設計の「改訂の往復」では、econometrician が読む各ラウンドの区切りに、`bash "$LAYER_DIR/tools/run" phase_timer.py mark --label "design_round_N" --file "$OUTPUT_DIR/.phase_timing.jsonl"` を打つ。mayor が読む各回の区切りには、同じ形で、`--label "mayor_design_round_N"` を打つ。
- mayor の呼び出しは、分析のタスクの計測と同じ `task-start` と `task-end` で計測してよい。打つかどうかは任意で、失敗しても先へ進む。首長チェックでは `--task "mayor_check"` を、首長レビューでは `--task "mayor_review"` を付ける。呼び出しの形は上の行と同じで、`--file "$OUTPUT_DIR/.phase_timing.jsonl"` まで付ける。計測に手間をかけすぎない（計測は、分析の正しさに影響しない）。
- 各ゲートを、`gate-open` と `gate-close` で挟む。課長が考える時間を、一つの区間として記録するためである。課長に示す直前に `gate-open --gate "<id>"` を打ち、課長が答えた時点で（承認を受けて次の行動をする前に）`gate-close --gate "<id>"` を打つ。`<id>` は、`requirements`（要件の確認）、`plan`（計画の確認）、`results`（結果の確認）、`final`（最終確認）である。計測のために、ゲートで示す中身や尋ね方を変えることはしない。
- 最終確認のあとに、`bash "$LAYER_DIR/tools/run" phase_timer.py report --file "$OUTPUT_DIR/.phase_timing.jsonl"` を打ち、出力された集計を課長に示す。

## 2. 工程の計測の打ち漏れの確認

工程に入るたびに、`start` と `end` を対にして打つ。各工程を一度ずつ通った案件では、打ち漏れが無ければ、`start` と `end` は 7 回ずつになる（researcher に調査を依頼しない案件では、`research` の分が無いので、6 回ずつになる）。差し戻しなどで同じ工程をもう一度通ったときも、そのたびに打つので、その分だけ多くなる。

| 工程 | `start` を打つ時点 | `end` を打つ時点 |
|------|------------|-----------|
| `requirements` | 要件整理（案件の初め） | 要件の確認で承認を受けたあと |
| `research` | 先行研究と外部データの調査（researcher に依頼する場合だけ） | 調査の終わり |
| `design` | 分析設計 | 改訂の往復が、mayor と econometrician の両方について終わったあと |
| `preprocess` | 前処理の初め（外部データの作業と、data-analyst への依頼より前） | data-analyst が `survival_result` を返したとき |
| `execution` | 分析実行（計画の確認のあとの最初の行動） | data-analyst が返したとき（結果の確認の前） |
| `verification` | 結果検証（往復の前の結果の写しを取った直後） | 結果検証の「審査の往復」を終えたとき（結果の確認の `gate-open` より前） |
| `report` | レポート作成（結果の確認のあとの最初の行動） | report-writer の書いたものの確認と、首長レビューを終えたあと |

## 3. ゲートの計測の打ち漏れの確認

四つのゲートでは、どれも、`gate-open` と `gate-close` の両方を必ず打つ。課長に示す直前に `gate-open` を打ち、課長が答えた時点で（承認を受けて次の行動をする前に）`gate-close` を打つ。課長に示すたびに対にして打つので、各ゲートを一度ずつ通った案件では、`gate-open` と `gate-close` は 4 回ずつになる。打ち漏れやすいのは、要件の確認と計画の確認の `gate-close` である（次の工程へ進む前に、閉じるのを忘れやすい）。承認を受けたら、次の行動の前に、まず `gate-close` を打つ。

| ゲートの id | `gate-open` を打つ時点 | `gate-close` を打つ時点 |
|---------|-----------------|------------------|
| `requirements` | 要件のまとめを示す直前 | 課長が答えた時点（`requirements` の `end` の前） |
| `plan` | 計画書と、変数が分析に使えるかどうかを示す直前（前処理を終えたあと） | 課長が答えた時点（`execution` の `start` の前） |
| `results` | 結果のまとめを示す直前 | 課長が答えた時点（`report` の `start` の前） |
| `final` | 報告書を示す直前 | 課長が答えた時点（`phase_timer.py report` で集計を出力する前） |

`gate-close` は、計測のためだけに打つ。ゲートでの承認の進め方と、尋ね方は変えない。`gate-close` を打ち忘れると、`phase_timer.py report` の集計で、「Human-gate total」（ゲートで課長が考えた時間の合計）と「Agent compute time」（エージェントが計算した時間）が、正しく分かれなくなる。

## 4. 次のサイクルの計測

次のサイクル（`playbooks/flow.md` → 「次のサイクル」）では、計測の記録を、そのサイクルの作業フォルダに、新しく作る（`phase_timer.py reset`）。工程とゲートの計測は、1 サイクル目と同じ位置で打つ。次のサイクルは、分析設計から始まるので、工程の `requirements` と `research`、ゲートの `requirements` は、打たない。計画の確認と結果の確認で、課長の答えを待たないときは、`gate-open` を、課長に示す直前に打ち、`gate-close` を、先へ進む前に打つ。各工程と各ゲートを一度ずつ通ったサイクルでは、`start` と `end` は 5 回ずつ、`gate-open` と `gate-close` は 3 回ずつになる。最終確認のあとの集計（`phase_timer.py report`）は、サイクルごとに出力する。
