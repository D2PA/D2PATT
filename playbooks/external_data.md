# 外部データの扱い方

この文書は、PM が、researcher に調査を依頼する手順（1 節）と、外部データを扱う手順（2 節から先）の本体である。この文書を読むのは、PM である。PM は、researcher に調査を依頼する案件で 1 節を、`external_data_requested` が true の案件で 2 節から先を読む。チームの決まりは `CLAUDE.md` が定める。この文書と `CLAUDE.md` が食い違うときは、`CLAUDE.md` に従う。計画の確認で課長に示す文面（【外部データ】と【比較に使う参考値】の節）と、その示し方は、`playbooks/flow.md` の「計画の確認」にある。

## 1. researcher への調査の依頼

PM は、先行研究を調べると決めた案件と、`external_data_requested` が true の案件で、以下を行う（決め方は、`playbooks/flow.md` → 「先行研究と外部データの調査」が定める）。どちらにも当たらない案件では、計測も、researcher への依頼もしない。

調査を行うときだけ、計測を始める（行わないときは、計測もしない）。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py start --phase "research" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

PM は、要件の確認のあとに、researcher に、調査を依頼する。researcher は、PM が調べると決めた案件では、先行研究を探す。`external_data_requested` が true の案件では、公開されているオープンデータの候補を探す。この調査で、分析の流れを止めることはしない。先行研究も、候補も、一つも無くても、先へ進む。依頼で渡すのは、要件のまとめ、データ検査の結果、様式の三つのファイルの場所（`requirements_path`、`data_audit_path`、`schema_path`）と、先行研究を調べるかどうか（`prior_research_requested`）である。researcher は、三つのファイルを Read で読む。外部データの候補を探すかどうかは、researcher が、要件のまとめの `external_data_requested` から読む。PM は、ResearchOutput（形は `agents_ICD/schemas/research-output.json` が定める）を受け取り、`$OUTPUT_DIR/research_candidates.json`（絶対パス）に保存する。このファイルに記録するのは提案だけで、外部データそのものは保存しない。依頼と返答の形は、`agents_ICD/research_ICD.md` が定める。

researcher が Read で開けるのは、上の三つのファイルだけである。ほかのファイルを開こうとすると、フックが止める。researcher が「関門で止められた」と報告してきたときは、何も見つからなかったものとして扱い、先へ進む。止められたのは、仕組みが決めたとおりに働いたためであり、このツールの故障ではない。

保存したら、次のコマンドで、様式どおりかを確かめる。

```bash
bash "$LAYER_DIR/tools/run" validate_icd.py research-output "$OUTPUT_DIR/research_candidates.json"
```

終了番号によって、次のように進む。

- 0 のとき：そのまま先へ進む。分析設計では、このファイルの場所を、analysis-designer への依頼に付ける（どの候補を使うかは、analysis-designer が決める）。
- 1 のとき：様式から外れている。PM は、エラーの出力をそのまま添えて、researcher に直してもらう。やり直しは一度だけである。返ってきたものを同じ場所に保存し直し、同じコマンドで確かめる。二度目も外れていたら、そのファイルの名前を、同じフォルダの `research_candidates_invalid.json` に変え、何も見つからなかったものとして扱って、先へ進む。名前を変えるのは、あとの工程（分析設計と、報告書の参考文献）が `research_candidates.json` を読むことになっているので、様式から外れたままの書類を、その名前で残さないためである。ここで分析の流れを止めない。
- 2 のとき：道具が処理できなかった（呼び出し方の誤り、ファイルが無い、読み込んだ JSON が壊れている、など。原因は、道具が画面に出した説明に書いてある）。止まって、原因を課長に報告する。自動でやり直さない。

`external_data_requested` が true の案件で、様式の検証に通らなかったときと、関門で止められて候補が一つも無くなったときは、そのことを、計画の確認で課長に一行で伝える。false の案件では、伝えない。課長は、外部データを求めていないためである。この場合、計画書の `external_data` は空になるので、`playbooks/flow.md` の「計画の確認」で示す【外部データ】の節は省かれる。そのため、この一行は、節の外に、このツールの中だけで使う言葉を使わずに書く。たとえば、「外部データの候補は、受け取った形が決まったものと合わなかったため、今回は使いませんでした」と書く。

調査を終えたら（調査を始めたあとで、途中で打ち切った場合も）、調査の計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py end --phase "research" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

## 2. 前処理の中で行う外部データの作業

この節の作業は、計画書の `external_data` が空でないときだけ行う。いつ行うかは、`playbooks/flow.md` → 「前処理」が定める。

### 2-1. 取得

取得の計画は、PM が手で書かない。`fetch_external.py` を `--from-brief` を付けて動かすと、計画書の `external_data` から、道具が取得の計画を作る。こうすることで、URL を AI が手で写すことが、一度も無くなる。

```bash
bash "$LAYER_DIR/tools/run" fetch_external.py \
  --from-brief "$OUTPUT_DIR/analysis_brief.json" \
  --out-dir "$CASE_DIR/external" \
  --manifest "$OUTPUT_DIR/external_manifest.json"
```

終了番号によって、次のように進む。

- 0 のとき：すべての外部データが使える。下の「外部ファイルの構造把握」へ進む。
- 1 のとき：`external_manifest.json` を読み、取得に失敗した外部データを、理由ごとに分ける。
  - `manual_file_missing`（課長がファイルを置くのを待っている）のとき：課長に、ファイルを置くよう頼む。置き場所は、その外部データの `path`（道具が作っておいた、ファイルを置くためのフォルダの絶対パス）を、機械的に写して伝える。打ち直さず、短くせず、言い換えない。フォルダの名前は `src_ef4135a64096` のような、意味の読み取れない文字列になることがあるので、写し間違えると、そのまま「置いたのに見つからない」という事故になるためである。頼む文面は次のとおりである。

    ```
    【[source_name] のファイル配置をお願いします】
    - 配置先フォルダ: [manifest エントリの path を機械的に転記]
    - このフォルダの直下にファイルを **1つだけ** 入れてください。
    - ファイル名は自由です（リネーム不要——ダウンロードしたままの名前で構いません）。
    - サブフォルダの中は見ません。
    - 取得手順: [manual_instructions]
      ※ 手順の文中に保存名・保存先の指定があっても、**上のフォルダ案内が優先**します。
    ```

    課長から、置いたという報告を受けたら、同じコマンドをもう一度動かす。もう一度動かしても害は無く、すでに取得したものは、取得し直さずに使う（`cached`）。
  - `manual_multiple_files`（フォルダに複数のファイルがある）のとき：どれを使うかを、道具は推測しない。PM は、その外部データの `manual_files_found` をそのまま課長に示し、フォルダの直下にファイルを一つだけ残すよう頼む（置き場所は、同じく `path` を機械的に写して伝える）。課長から、整理したという報告を受けたら、同じコマンドをもう一度動かす。
  - それ以外の失敗（`host_not_allowed` や、HTTP のエラーなど）のとき：PM は、自分の判断で解決することも、その外部データの扱いを変えて進めることもしない。失敗した外部データと理由を記録し、`playbooks/flow.md` → 「外部データの示し方」に従って、計画の確認で課長に示す。設計は変えない。その外部データの変数は、`check_survival.py` の検査で `not_found` か `degenerate` として現れるが、原因が取得の失敗であることを、PM が計画の確認ではっきり伝える。
- 2 のとき：道具が処理できなかった（計画書の外部データの指定の誤りや、呼び出し方の誤り、など。原因は、道具が画面に出した説明に書いてある）。止まって、原因を課長に報告する。自動でやり直さない。

### 2-2. 外部ファイルの構造把握

取得に成功した外部データだけを対象にする。CSV の外部ファイルには、`profile_data.py` を動かして、実際の列名を得る（得るのは、構造の情報だけである。引数は、`--help` で確かめて使う）。CSV でないファイル（xlsx と json）は、PM が構造を把握する手順を省く。そのときは、下の「外部列名の解決」で、分析計画で使う列名を、そのまま使ってよい。列名が合っていなければ、`check_survival.py` の検査で見つかる。構造を確かめずに列名を使ったことを、計画の確認で一言書き添える。

### 2-3. 外部列名の解決

この手順は、前処理を依頼する前に行う。判断のしかたは、`playbooks/flow.md` の「前処理」にある「列名の解決」と同じである。外部データのエントリは、`use_mode` によって二つに分かれる。結合の指定（`external_merges`）を作るのは、`merge` のエントリだけである。

`reference` のエントリは、結合しない。このモードは、結合のキーを持たないデータを、比べる相手として使うためのものだからである。列名の解決も、`external_merges` への記入も行わず、代わりに、前処理の依頼で、`external_references` として渡す。参照値は、分析に使う CSV の列にならないので、`check_survival.py` の検査の対象にもならない（analysis-designer は、参照値の列を、タスクの `target_variables` に書かない。この決まりは `.claude/agents/analysis-designer.md` → 「外部データの選び方」にある）。

`merge` の各エントリについて、`external_keys` と `variables_to_use` を、外部ファイルの構造把握で得た実際の列名に合わせる。`local_keys` が、結合する分析の表（`analysis_table`）のもとにする表の列名（データ検査の結果）と一致するときは、そのまま使う。その分析の表を作るときに data-scientist が加える列（派生列など）の名前のときも、そのまま使う。もっともらしい一致が見つからない外部の列は、推測で埋めない。その変数を「未解決」として記録し、計画の確認で課長に示す。解決した結果から、`external_merges` を組み立てる。

`path` には、manifest（`external_manifest.json`）にある、その外部データの `path` を、そのまま写す（manifest の `path` は、すでに絶対パスである。自分で組み立てず、打ち直さない）。`manual` 型のファイルは、課長が付けた自由な名前で、ファイルを置くためのフォルダの中に置かれる。そのため、案件フォルダの `external/` の直下の、決まった名前の場所には無い。ファイルの名前は、manifest でだけ分かる。組み立てる形は次のとおりである。

```json
"external_merges": [
  {
    "source_name": "...",
    "analysis_table": "<結合する分析の表の名前。計画書の external_data の analysis_table をそのまま>",
    "path": "<manifest エントリの path をそのまま転記（既に絶対パス）>",
    "format": "csv|xlsx|json",
    "local_keys": ["..."],
    "external_keys_actual": ["..."],
    "columns": [ { "actual": "<実列名>", "rename_to": "<分析計画で使う列名>" } ],
    "granularity": "<JoinSpec.external_granularity>"
  }
]
```

## 3. 参照値の抽出

`external_references` の各エントリは、計画書と manifest から、機械的に写して組み立てる。`path` と `sha256` は、manifest に書かれたものだけを使い、自分で組み立てず、打ち直さない。組み立てる形は次のとおりである。

```json
"external_references": [
  {
    "source_name": "<brief エントリの source_name>",
    "path": "<manifest エントリの path をそのまま転記（既に絶対パス）>",
    "sha256": "<manifest エントリのハッシュ>",
    "variables_to_use": ["<分析計画で使う列名をそのまま>"],
    "granularity_and_period": "<brief エントリの granularity_and_period>"
  }
]
```

data-scientist は、これを受けて、指定された変数だけを集計値として取り出し、`$OUTPUT_DIR/reference_values.json`（出典のハッシュ値と、粒度と時点を付ける）に書く。参照値を取り出すのは、前処理での一度だけである。すべてのタスクが、同じ数値を、同じファイルから読むためである。data-analyst は、このファイルの絶対パスを、`reference_values_path` として返す。PM は、この値を、分析実行まで覚えておく（分析実行の依頼に入れるため。`external_refs` が空でないタスクに渡すのは、data-analyst である）。
