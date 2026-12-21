# 案件を進める手順

この文書は、PM が案件を進める手順の本体である。この文書を読むのは、PM である。チームの決まりは `CLAUDE.md` が定める。この文書と `CLAUDE.md` が食い違うときは、`CLAUDE.md` に従う。

案件は、七つの工程と四つのゲートを、決まった順に通って進む。ゲートとは、PM が課長に判断を仰ぎ、課長の承認を得るまで先へ進まない場面である。ゲートは、要件の確認、計画の確認、結果の確認、最終確認の四つである。分析の一回りを、サイクルと呼ぶ。1 サイクル目は、案件の始めから最終確認までである。最終確認のあと、課長が望めば、次のサイクルに進む。次のサイクルでは、分析設計から最終確認までを、もう一度行う。ただし、次のサイクルの計画の確認と結果の確認では、PM は、課長に示したあと、課長の答えを待たずに進む。課長の答えを待つ場合は、「次のサイクル」が定める。

工程とゲートには、通る順に 1 から 11 までの番号を振ってある。12 番は、次のサイクルの手順である。番号は順序を示すためのもので、文の中でほかの節を指すときは、番号ではなく名前で指す。あとで間に節を足すと番号は振り直すが、名前で指していれば、その参照は変わらない。

## 1. 要件整理

### 受付の準備

PM は、はじめに、分析層の根の実値（`$LAYER_DIR` の中身）を確かめる。`$LAYER_DIR` はシェルの中でだけ展開されるので、Read や Write にパスを渡すときと、課長に場所を示すときは、ここで確かめた実値を使う（`CLAUDE.md` → 「動かすときの約束」）。このあとに出てくる `<層の根>` は、この実値（絶対パス）に置き換えて使う。

```bash
echo "$LAYER_DIR"
```

### 設定の確認

案件を始める前に、毎回、最初に 1 回だけ行う。PM は、レビューの往復の回数の上限と、追加の分析の件数の上限（どちらも `<層の根>/config.json` に書いてある）を確かめたいかを、課長に尋ねる。尋ねる文面は次のとおりである。

```
分析を始める前に、レビュー往復・追加分析件数の上限設定を確認しますか？

1. 確認する — 現在の設定値と意味をお見せし、必要なら変更します
2. すぐに始める — 現在の設定のまま進めます
```

課長が「すぐに始める」を選んだら、設定を変えずに、下の「受付」へ進む。

課長が「確認する」を選んだら、PM は、`<層の根>/config.json` を Read で読み、項目ごとに、いまの値と `description`（項目の説明）を、平易な日本語で課長に示す。項目のキーの名前（`design_max_rounds` など）も添える。課長が、このあとの指示で、項目を名前で指せるようにするためである。示す形は次のとおりである。

```
【現在の設定】
- 分析設計のレビュー往復の上限（design_max_rounds）: [いまの値]
  [description を平易に言い換えたもの]
- 分析設計での首長との往復の上限（mayor_design_max_rounds）: [いまの値]
  [同上]
- 結果検証のレビュー往復の上限（verification_max_rounds）: [いまの値]
  [同上]
- 探索的追加分析の件数上限（max_result_additions）: [いまの値]
  [同上]
- レポート作成での首長との往復の上限（mayor_report_max_rounds）: [いまの値]
  [同上]

変更したい項目があれば教えてください。無ければこのまま始めます。
```

課長がチャットで変更を指示したら、PM は、`<層の根>/config.json` のうち、その項目の `value` だけを Edit で書き換える。`description` は書き換えない。書き換えたら、必ず、次のプログラムで設定を検査する。

```bash
bash "$LAYER_DIR/tools/run" harness_config.py
```

終了番号が 0 なら、プログラムが出力した値（実際に使われる設定の値）を、上と同じ形で、項目の名前を添えて課長に示す。JSON そのものは見せない。課長に確かめてもらってから、下の「受付」へ進む。終了番号が 2 なら（値が範囲の外にある、型が違う、など）、画面に出た理由をそのまま課長に見せ、値を直すか、元に戻すかを尋ねる。PM が自分の判断で値を丸めたり、黙って直したりしない（`CLAUDE.md` → 「動かすときの約束」）。課長が納得する設定になるまで、書き換えと検査を繰り返してよい。

上限の設定は、この場面でだけ確かめ、変える。PM は、このあとの「案件フォルダの作成」で、設定を案件フォルダに写す。写した設定は、案件が終わるまで変わらない。案件の途中で課長が設定を変えたいと言ったときは、PM は、この案件の上限は変えられないことと、次の案件を始めるときの設定の確認で変えられることを、課長に伝える。PM は、案件の途中で、`config.json` も、案件フォルダの写しも書き換えない。

### 受付

`<層の根>/input` は受付箱である。課長は、案件を始める前に、ここに、分析するデータのファイル（CSV か Excel）を置く。ファイルは、いくつ置いてもよい。PM は、受付箱を Read で見て、使えるファイルの名前だけを課長に示す。懸念があるかどうかが決まるまでは、ファイルの中身を読まない。ここで、次のように分かれる。

- 受付箱が空のとき：案件の番号を付けず、ファイルも移さない。データを置くよう、課長に平易な言葉で頼んで待つ。文面は「分析するデータが見つかりません。`<層の根>/input` に CSV か Excel のファイルを置いてから、もう一度お知らせください。」とする（`<層の根>` は実値に置き換えて示す。課長は、このフォルダを自分で開く）。
- ファイルがあるとき：一つでも、複数でも、そのまま、下の「案件フォルダの作成」へ進む。どのファイルを分析に使うかは、ここでは尋ねない。PM は、ファイルをすべて案件フォルダに移し、下の「表をそろえる」で、表ごとの CSV にそろえる。

### 案件フォルダの作成

案件の名前は、課長に尋ねない。入口での質問を増やさないためである。名前は、次のコマンドが、`YYMMDD_NN`（日付の 6 桁と、2 桁の連番）の形で機械的に付ける。同じ日付のフォルダが既にあれば、それを飛ばして、空いているいちばん小さい番号を使う。既にあるフォルダの名前を読み取って番号を決めるのではないので、名前が崩れたフォルダがあっても、このコマンドは失敗しない。

```bash
TODAY="$(date +%y%m%d)"
NN=1
while [ -e "$LAYER_DIR/projects/${TODAY}_$(printf '%02d' "$NN")" ]; do NN=$((NN + 1)); done
CASE_NAME="${TODAY}_$(printf '%02d' "$NN")"
CASE_DIR="$LAYER_DIR/projects/$CASE_NAME"
mkdir -p "$CASE_DIR/input" "$CASE_DIR/output/cycles/cycle_1" "$CASE_DIR/external"
mv "$LAYER_DIR/input/"* "$CASE_DIR/input/"
echo "$CASE_NAME"
echo "$CASE_DIR"
```

このコマンドが出力した `CASE_NAME` と `CASE_DIR` の実値を、案件が終わるまで覚えておく。このあとのパスは、すべてこれをもとに決める。

```bash
OUTPUT_DIR="$CASE_DIR/output/cycles/cycle_1"
```

`OUTPUT_DIR` は、いまのサイクルの作業フォルダである。計画書、結果、指摘書、報告書など、そのサイクルで作るファイルは、すべてここに保存する。1 サイクル目の作業フォルダは、`output/cycles/cycle_1` である。次のサイクルに進むたびに、`cycle_2`、`cycle_3` と、新しい作業フォルダを作る（「次のサイクル」）。課長が最終承認をした報告書は、そのたびに、`$CASE_DIR/output` の直下にも写す（「最終確認」）。

ファイルは、写すのではなく、移す。受付箱を空にしておき、次の案件がいつも空の受付箱から始まるようにするためである。移す操作はファイルの中身を読まないので、懸念の宣言（下の「入口の二つの質問」）より前に行ってよい。

保存先を、課長に一言で伝える。このツール固有の言葉は使わず、質問もしない。たとえば、次のように伝える。

```
今回の成果物は projects/260717_01 に保存します。
```

フォルダに意味のある名前を付けたいときは、案件を終えたあとに、フォルダの名前を変えればよい。案件を終えたあとに、このフォルダの名前を前提に動く道具は無い。

案件フォルダができたら、まず、次のコマンドで、上限の設定を案件フォルダに写す。`config.json` に書かれていない項目は、道具に組み込まれた値を写す。

```bash
bash "$LAYER_DIR/tools/run" harness_config.py --write-snapshot "$OUTPUT_DIR/.config_snapshot.json"
```

この案件では、`round_counter.py` と `check_result_lock.py` は、上限の値をこの写しから読み込み、`config.json` は読み込まない。そのため、案件の途中で `config.json` を書き換えても、この案件の上限は変わらない。

終了番号が 0 なら、先へ進む。0 以外なら、止まって、画面に出た説明を課長に示す（`CLAUDE.md` → 「動かすときの約束」）。PM は、写しを自分で作ったり、書き換えたり、消したりしない。次のサイクルの作業フォルダには、PM が、この写しを、そのまま写す（「次のサイクル」のコマンドで行う）。

続けて、計測の記録を初期化し、要件整理の計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py reset --file "$OUTPUT_DIR/.phase_timing.jsonl"
bash "$LAYER_DIR/tools/run" phase_timer.py start --phase "requirements" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

### 入口の二つの質問

懸念があるかどうかの決め方は、`rules/security.md` → 「懸念の宣言」が定める。PM は、課長に次の二つを尋ね、答えを記録する。

1. `security_concern`：「このデータに、個人を特定できる情報や、外部に出してはならない情報は含まれていますか？」と尋ねる。課長が明示的に「含まれていない」と答えない限り、`true`（懸念ありとして扱う）とする。
   - `true` のとき：データ監査とマスキングを行う。
   - `false`（懸念なし）のとき：データ監査は行わない。`pii_columns` を空にするので、マスキングで値を置き換える列も無い（前処理の手順は、懸念ありのときと同じである。下の「5. 前処理」）。構造の情報は `profile_data.py` で得る。PM は、生データを直接読まない。
2. `external_data_requested`：「外部のオープンデータ調査は必要ですか？」と尋ねる。`false` なら、外部データの候補は探さない。先行研究を調べるかどうかは、課長に尋ねず、PM が決める（下の「3. 先行研究と外部データの調査」）。

### 表をそろえる

PM は、入口の二つの質問のあとに、`prepare_tables.py` を動かして、案件フォルダに移したファイルを、表ごとの CSV（表の CSV）にそろえる。`prepare_tables.py` は、CSV のファイルを一つの表にし、Excel のファイルをシートごとに一つの表にする。値の無いシートは、表にしない。このあとの工程では、どの役も道具も、課長が置いたファイルではなく、表の CSV を読む。PM は、懸念ありとして扱う案件でも、懸念なしの案件でも、`prepare_tables.py` を動かす。

```bash
bash "$LAYER_DIR/tools/run" prepare_tables.py \
  --input-dir "$CASE_DIR/input" \
  --output-dir "$CASE_DIR/input/tables"
```

`prepare_tables.py` は、表ごとに見出しの行を探し、見出しを 1 行目に置いた CSV を書く。表の上にある表の題や注の行と、表の下にある注や出典の行は、除く。見出しが 2 行以上に分かれているときは、上下の見出しをつないで、一つの見出しにする。表の CSV と、表の一覧（`tables.json`）は、`$CASE_DIR/input/tables` に書く。表の一覧には、表ごとに、表の名前、元のファイルとシートの名前、見出しにした行、行と列の数と、道具が決めたことや確かめてほしいこと（`checks`）が書いてある。表にしなかったファイルとシートは、その理由と一緒に、`skipped` に書いてある。画面には、表の一覧と同じ中身が出る。列の名前と値は、表の一覧にも画面にも出ない（`rules/security.md` → 「プログラムが行う確認と処理」）。

PM は、`checks` がある表について、道具が決めたことと、確かめてほしいことを、課長に知らせる。たとえば、「〇〇のシートは、3 行目を見出しにし、上の 2 行は、表の題とみなして除きました。違っていれば、見出しの行を教えてください。除いた行に、単位や時点が書いてあれば、それも教えてください。」のように伝える。知らせたあとは、課長の答えを待たずに、下の「要件の聞き取り」へ進む。

課長が、見出しの行が違うと答えたときは、PM は、その表の見出しの行を `--header-row` で指定して、上のコマンドをもう一度動かす。指定は `"<表の名前>=<行>"` の形で書き、見出しが 2 行以上のときは `"<表の名前>=<始めの行>-<終わりの行>"` の形で書く。行は、元のファイルでの行の番号である。見出しの行を指定する表が複数あるときは、表ごとに `--header-row` を書く。あとで道具をもう一度動かすときも、同じ `--header-row` を書く。道具は、動かすたびに、表の CSV と表の一覧を、すべて作り直す。

表にしなかったファイルがあるとき（値の無いシートは除く）は、PM は、ファイルの名前と、表にしなかった理由を、課長に示す。分析に使うファイルであれば、PM は、理由に書かれたとおりに保存し直して、受付箱に置き直すよう、課長に頼む。置き直すファイルの名前は、元のファイルと同じにしてもらう（形式を変えたときは、拡張子だけが変わる）。課長が置き直したら、PM は、次のコマンドで、受付箱のファイルを案件フォルダに移し（同じ名前のファイルは置き換わる）、上のコマンドをもう一度動かす。形式を変えて置き直したときは、元のファイルが、表にしなかったファイルとして一覧に残るが、PM は、そのことを課長に尋ね直さない。

```bash
mv "$LAYER_DIR/input/"* "$CASE_DIR/input/"
```

道具をもう一度動かすと（見出しの行を指定したときも、課長がファイルを置き直したときも）、表の CSV が変わる。そのため、PM は、データの把握をすでに行っていたときは、データの把握からやり直す。そのあとの工程（要件の確認、先行研究と外部データの調査、列ごとの集計値の作成、分析設計など）をすでに行っていたときは、それらも順にやり直す。要件の確認では、課長に示し直して、承認を受け直す。分析設計を始めていたときは、「4. 分析設計」の初めから、書いてある順にやり直す。分析設計の計測も、ラウンドの回数の記録の初期化も、やり直す。表が変わると、計画を新しく作るので、mayor と econometrician に、初めから読んでもらうためである（課長が計画を退けたときは、回数の記録を初期化し直さない。下の「6. 計画の確認（ゲート）」）。

`prepare_tables.py` が 0 以外の終了番号で終わったときは、PM は、止まって、画面に出た説明を課長に示す（`CLAUDE.md` → 「動かすときの約束」）。`prepare_tables.py` は、表が一つも作れなかったときも、0 以外の終了番号で終わる。

### 要件の聞き取り

PM は、課長に尋ねて、要件のまとめ（RequirementsSummary。形は `agents_ICD/schemas/requirements-summary.json` が定める）の項目を、すべて埋める。項目は、`municipality_name`、`policy_question`、`target_audience`、`analysis_questions`、`data_description`、`pii_columns`、`actionability_definition`、`constraints` である。表ごとの説明（`tables`）は、下の「データの把握」のあとに書く。`pii_columns` には、懸念ありとして扱う案件でだけ、個人情報にあたる列の候補を書く。候補を確定するのは要件の確認である。懸念なしの案件では、`pii_columns` を `[]` とする。`security_concern` と `external_data_requested` も、要件のまとめに記録する。

PM は、項目を埋めるために尋ねるときに、仮説を考える材料になる事実も尋ねる。analysis-designer が、仮説と競合仮説を考える材料にするためである。たとえば、課長が思い当たる理由、行政が選べる打ち手、データの集め方（誰が、いつ、どのように記録したか）を尋ねる。この材料として尋ねることは、事実に限る。課長に、仮説を立てることや、仮説を選ぶことは求めない。何を、いくつ尋ねるかは、PM が決める。課長が答えられないことは、そのままにして、先へ進む。聞いた事実は、一つの事実を一つの文にして、要件のまとめの `background_notes` に書く。聞いた事実が無ければ、この欄は書かない。

### データの把握

要件の確認の前に、PM は、表ごとに、データの構造を把握する。やり方は、入口で課長が宣言した `security_concern` によって分かれる。

懸念ありとして扱う案件（`security_concern` が true。こちらが既定である）では、PM は、data-analyst にデータ監査を依頼する。依頼には、すべての表の CSV の保存場所を、次の JSON で書く。PM は、生データを読まない。

```json
{ "request_type": "data_audit", "csv_paths": ["<表の CSV の絶対パス。案件フォルダの input/tables/ 配下。すべての表を並べる>"] }
```

data-analyst は、監査の実行を data-scientist に依頼し、データ監査の結果（DataAuditResult。形は `agents_ICD/schemas/analysis-output.json#/$defs/DataAuditResult` が定める）を返す。データ監査の結果には、表ごとに、列名、型、値の分布から見つけた、個人情報にあたる列の候補が含まれる。

懸念なしの案件（`security_concern` が false）では、データ監査を依頼しない。PM は、生データを Read で直接開かない。代わりに、`profile_data.py` を `tools/run` を通して動かし、すべての表の CSV を渡して、プログラムが出力する DataAuditResult の形の JSON（各表の `quality_issues` は `[]`）を受け取る。`profile_data.py` は、構造の情報だけを出力する。

```bash
bash "$LAYER_DIR/tools/run" profile_data.py --input "$CASE_DIR"/input/tables/*.csv
```

PM は、出力された JSON を読み取り、データ検査の結果（DataAuditResult）と、データの概要を得る。データ検査の結果の形は `agents_ICD/schemas/analysis-output.json#/$defs/DataAuditResult` に従い、表ごとの結果が `tables` に並ぶ。表ごとに、表の名前（`table`）、`n_rows`、`n_cols`、`columns`、`missing_counts`、`duplicate_rows`、`quality_issues`（`[]`）が入る。

懸念なしの案件では、監査のためにエージェントを呼ばない。また、`pii_columns` を `[]` のままにするので、あとの前処理で、マスキングで値を置き換える列は無い。ただし、前処理の手順は、懸念ありとして扱う案件と同じである。data-analyst は、分析の表ごとに `mask_pii.py` をかけて、値を変えずに写す（下の「5. 前処理」）。懸念なしの案件でも、同じ形のデータ検査の結果が得られるので、要件の確認で課長に示すことも、分析実行で `data_audit` を受け渡すこと（下の「分析実行」）も、懸念ありとして扱う案件と同じように行える。

どちらの場合も、PM は、得たデータ検査の結果を、項目を一つも落とさずに、`$OUTPUT_DIR/data_audit.json` に Write で保存する。このあとの工程では、データ検査の結果を依頼の文に貼らず、このファイルの場所を渡す。受け手は、このファイルを Read で読む。

データ検査の結果を保存したら、PM は、要件のまとめの表ごとの説明（`tables`）を下書きする。表ごとに、表の名前（`table`。表の一覧にある名前を、そのまま書く）と、1 行が何を表すか（`row_unit`）を書く。いつの時点のデータか（`period`）と、ほかの表とどの列でつながるか（`relations`）は、分かるときに書く。PM は、課長から聞いたことと、表の一覧とデータ検査の結果から分かることだけを書く。下書きは、要件の確認で、ほかの項目と一緒に課長に示す。

## 2. 要件の確認（ゲート）

PM は、要件のまとめ（RequirementsSummary）を作り、データの概要と合わせて、課長に示す。懸念ありとして扱う案件では、データの概要として、データ監査の結果にもとづくデータの品質の報告を示す。示す形は次のとおりである。

```
【要件サマリー】
- 自治体名: [municipality_name]
- 政策課題: [policy_question]
- レポート対象読者: [target_audience]
- 分析で答えたい問い: [analysis_questions — 箇条書き]
- 使用データ: [tables — 表ごとに、表の名前（元のファイルとシート）、行数、1 行が何を表すか、時点、ほかの表とのつながり]
- 個人情報候補列（監査結果より）: [DataAuditResult の各表（tables）の quality_issues にある PII 候補を、表の名前と一緒に]
- 行動可能性: [actionability_definition]
- 制約: [constraints]
- 背景として伺ったこと（あるときのみ）: [background_notes — 箇条書き]

【データ品質レポート】
[DataAuditResult を表ごとに要約：行数・列数・欠損・重複・品質指摘・PII候補]
```

示す直前に、ゲートの計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-open --gate "requirements" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

このゲートでは、課長の承認を得るまで、先（先行研究と外部データの調査、分析設計）へ進まない。PM は、課長に「この要件で合っていますか？」と尋ねる。

- 懸念ありとして扱う案件では、「個人情報列を確認・最終確定してから先へ進みます。」と伝え、個人情報にあたる列を課長に確定してもらう。確定した `pii_columns` を、要件のまとめに記録する。
- 懸念なしの案件では、`pii_columns` は `[]` のままにする。個人情報にあたる列を確定する作業は無く、要件だけを確かめてもらう。

### 自由記述の欄の扱い

この確認は、`security_concern` が true で、かつデータ監査の結果に自由記述らしい列の指摘があるときだけ行う。PM は、指摘された列ごとに、次の文面で課長に選んでもらう。

```
自由記述の欄（〔列名〕）が見つかりました。個人情報のマスキングは列ごとの置き換えなので、自由記述の中に書かれた名前・地名・連絡先までは消せません。この欄の扱いを選んでください。

1. 分析に使う——文章はそのまま AI に送られ、要約や分類に使われます
2. 分析に使わない——この欄は列ごと伏せ字にします
```

課長が「分析に使わない」を選んだ列は、確定する `pii_columns` に加える。そのあとは、ほかの個人情報にあたる列と同じ手順でマスキングされる。このための新しい仕組みは作らない。「分析に使う」を選んだ列は、そのままにする。どちらを選んだ場合も、列ごとに、列名と、分析に使うかどうかを、要件のまとめの `free_text_columns` に記録する。`security_concern` が false の案件と、データ監査が自由記述らしい列を指摘しなかった案件では、この確認を行わず、`free_text_columns` も書かない。

### 計測の終了と要件のまとめの保存

課長が答えたら、次のことをする前に、まず `gate-close` でゲートの計測を終える。自由記述の欄の扱いを別に尋ねるときや、課長が直しを求めて、直したものを示し直すときは、尋ねる直前と示す直前に、そのたびに `gate-open` を打ち、答えを受けたら `gate-close` を打つ。課長の承認を受けたら、続けて `end` で要件整理の計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-close --gate "requirements" --file "$OUTPUT_DIR/.phase_timing.jsonl"
bash "$LAYER_DIR/tools/run" phase_timer.py end --phase "requirements" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

承認を受けたあと、PM は、`security_concern`、`external_data_requested`、確定した `pii_columns`、課長が確かめた表ごとの説明（`tables`）を、要件のまとめに記録する。記録を終えた要件のまとめを、`$OUTPUT_DIR/requirements_summary.json` に Write で保存し、次のコマンドで、様式どおりかを確かめる。このあとの工程では、このファイルの場所を渡す。

```bash
bash "$LAYER_DIR/tools/run" validate_icd.py \
  requirements-summary "$OUTPUT_DIR/requirements_summary.json"
```

終了番号が 1 のとき（様式から外れている）は、PM は、画面に出た説明に従って、要件のまとめの形を直し、保存し直して、同じコマンドで確かめる。PM は、形だけを直し、課長が承認した中身は変えない。終了番号が 2 のとき（道具が処理できなかった）は、止まって、画面に出た説明を課長に示す。

## 3. 先行研究と外部データの調査

この工程では、researcher が、先行研究（研究で示された効果の大きさ、これまでの調査の結論、似た施策の評価など）と、外部データの候補を探す。何を調べるかは、次の二つで決まる。

- 先行研究を調べるかどうか：課長には尋ねず、PM が、要件の確認のあとに決める。課長が外部データを求めた案件でも、求めなかった案件でも、PM が決める。analysis-designer が仮説と定式化を考えるときに、先行研究が助けになりそうなら、調べる。助けにならないと判断したら、調べない。
- 外部データの候補を探すかどうか：`external_data_requested` が true のときだけ探す。

どちらも行わないときは、この工程を行わず、分析設計へ進む。どちらかを行うときは、PM は、`playbooks/external_data.md` → 「researcher への調査の依頼」を読み、その手順に従う。両方を行うときも、researcher への依頼は、一度だけである。

## 4. 分析設計

ラウンドの回数の記録（`round_counter.py` が管理する）を初期化する前に、分析設計の計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py start --phase "design" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

PM は、計画書（AnalysisBrief）の中身を自分で作らない。PM は、analysis-designer と、計画を読む二つの役（mayor と econometrician）の間の往復を取り次ぐ。analysis-designer は、計画を作り、改訂する。mayor は、首長の立場から、計画が政策の判断に使える結論を示せるかを見る。econometrician は、計画の手法を審査する。往復の回数の上限は、`tools/round_counter.py` で機械的に管理する。いまが何回目かは、PM の記憶ではなく、`round_counter.py` が書く状態ファイルの記録で決まる。計画書も同じで、中身は `$OUTPUT_DIR/analysis_brief.json` にあり、書き換えるのは `apply_brief_changes.py` だけである。PM は、計画書を直接書き換えない。依頼と返答の形は、`agents_ICD/design_ICD.md` が定める。

### `round_counter.py` が失敗したときの扱い

計測の道具（`phase_timer.py`）は、失敗しても工程を止めず、終了番号にかかわらず先へ進む。しかし、これは計測のためだけの扱いであり、`round_counter.py` には当てはめない。`round_counter.py` が失敗したら（0 以外の終了番号で終わったとき、または JSON を出力しなかったとき）、PM は、回数の記録のファイル（`.mayor_design_round_state.json` と `.design_round_state.json`）を自分で書かない。ラウンドの回数を、自分の記憶で代わりに数えることもしない。どちらをしても、ラウンドの上限が守られなくなり、しかもそのことが表に出ないためである。PM は、そこで止まり、終了番号と、画面に出た説明を課長に示し、直ってから続ける（`CLAUDE.md` → 「動かすときの約束」）。

### ラウンドの回数の初期化

往復の回数は、mayor との往復と、econometrician との往復とで、別々に数える。上限は、案件を始めたときに `config.json` から案件フォルダに写した値である（「案件フォルダの作成」）。mayor との往復の上限は `mayor_design_max_rounds` の値で、econometrician との往復の上限は `design_max_rounds` の値である。`round_counter.py` は、この値を、状態ファイルと同じフォルダにある写しから読み込む。PM は、`--max-rounds` を付けない。写しがあるときに付けると、エラーになり、回数の記録は作られない。PM は、次の二つのコマンドで、回数の記録を初期化する。

```bash
bash "$LAYER_DIR/tools/run" round_counter.py init \
  --phase mayor_design \
  --state-file "$OUTPUT_DIR/.mayor_design_round_state.json"
bash "$LAYER_DIR/tools/run" round_counter.py init \
  --state-file "$OUTPUT_DIR/.design_round_state.json"
```

### 列ごとの集計値の作成

PM は、初回の設計の前に、`summarize_data.py` を動かして、列ごとの集計値を作る。analysis-designer と econometrician が、列の中身（値の種類、分布、値ごとの件数）を知ったうえで、計画を作り、審査できるようにするためである。懸念ありとして扱う案件でも、懸念なしの案件でも、同じように動かす。

```bash
bash "$LAYER_DIR/tools/run" summarize_data.py \
  --input "$CASE_DIR"/input/tables/*.csv \
  --requirements "$OUTPUT_DIR/requirements_summary.json" \
  --output "$OUTPUT_DIR/data_summary.json"
```

`summarize_data.py` は、表ごとに、列ごとの集計値を計算し、`$OUTPUT_DIR/data_summary.json` に書く。個人情報にあたる列（`pii_columns`）と、自由記述の列（`free_text_columns`）は、`summarize_data.py` が要件のまとめから読み取り、どの表にあっても集計しない。画面には、書いたファイルの保存場所と、表ごとの行や列の数だけが出る。集計値の形は、`agents_ICD/design_ICD.md` → 「列ごとの集計値」が定める。

PM は、生データを Read で直接開かない。`data_summary.json` を、自分で書くことも、書き換えることもしない。このあとの工程では、このファイルの保存場所を渡す。

`summarize_data.py` は、表の CSV を読み、1 行目を見出しとして扱う。Excel のファイルは読まない。Excel のシートは、「表をそろえる」で、表の CSV になっている。

`summarize_data.py` が 0 以外の終了番号で終わったときは、PM は、列ごとの集計値が無いまま先へ進まない。止まって、画面に出た説明を課長に示す（`CLAUDE.md` → 「動かすときの約束」）。

PM は、列ごとの集計値を、案件につき一度だけ作る。計画の確認で課長が計画を退けて、分析設計へ戻ったときは、作り直さない。表の CSV を作り直したときだけは、作り直す（上の「表をそろえる」）。

### 初回の設計

PM は、Agent で analysis-designer を呼び、`step: "design"` の依頼を渡す。渡すのは、表の CSV の保存場所（`tables_dir`。案件フォルダの `input/tables`）、出力先（`output_dir`）、要件のまとめ、データ検査の結果、列ごとの集計値の場所である。researcher に調査を依頼し、返ってきた一覧が様式の検証に通った案件では、その一覧（`research_candidates.json`）の保存場所も渡す。PM は、計画書の初版を受け取り、受け取ったままの形で `$OUTPUT_DIR/analysis_brief.json` に Write で保存して、次のコマンドで様式を確かめる。

```bash
bash "$LAYER_DIR/tools/run" validate_icd.py \
  analysis-brief "$OUTPUT_DIR/analysis_brief.json"
```

`validate_icd.py` は、様式のほかに、分析の表とタスクの対応も確かめる。たとえば、各タスクが読む分析の表（`analysis_table`）が計画書の分析の表（`analysis_tables`）にあるかと、どのタスクも読まない分析の表が無いかを確かめる。終了番号が 1 のときは、PM は、初回の設計の依頼に、画面に出た説明（`validation_errors`）を加えて、analysis-designer をもう一度呼ぶ。analysis-designer は、説明に従って直した計画書の初版を、全体で返す。PM は、返ってきた初版で `analysis_brief.json` を上書きし、同じコマンドで確かめる。この出し直しは、ラウンドに数えない。2 回出し直しても通らないときは、PM は、止まって、画面に出た説明を課長に示す（`CLAUDE.md` → 「動かすときの約束」）。

計画書の全体は、初回の設計の返答（様式から外れたときの出し直しを含む）にだけ載る。このあとの往復では、analysis-designer も、mayor も、econometrician も、このファイルを読む。改訂は、変更点の一覧でやり取りする。計画書には、仮説の一覧（`hypotheses`）も入っている。仮説の一覧には、analysis-designer が考えた問いと仮説が、計画に入れなかったものも含めて書いてある。計画書には、分析の表（`analysis_tables`）と、タスクごとに読む分析の表（`analysis_table`）も書いてある。分析の表は、前処理で表の CSV から作る表で、分析のタスクは、この表を読む。派生列（年齢から年代の区分を作るなど、元のデータの列から作る列）が要る分析では、analysis-designer は、`target_variables` に、作ったあとの列名（たとえば `年代区分`）を書き、作り方を `rationale` に文で書く。analysis-designer は、個人情報にあたる列を、分析の変数として名指ししない。派生列は、前処理で実際に作られる（`.claude/agents/analysis-designer.md` → 「派生列の書き方」）。

### 改訂の往復

初回の設計のあと、mayor と econometrician が、交互に計画を読む。最初に読むのは mayor である。一方が読んで意見を返すたびに、analysis-designer がそれに答える（mayor が、直すことは無いと返したときを除く）。mayor が計画を読むことを、首長チェックと呼ぶ。

一方との往復は、次のときに終わる。

- mayor との往復：mayor が、直すことは無いと返したとき（`action_required` が false のとき）。または、mayor との往復の回数が上限に達したとき。analysis-designer の判断では終えない。
- econometrician との往復：analysis-designer が、econometrician への答えで、`verdict` に `done` を返したとき。または、econometrician との往復の回数が上限に達したとき。

PM は、読む役を、mayor、econometrician の順に、交互に回す。一方との往復が終わったあとは、もう一方との往復だけを続ける。往復を終えた役は、そのあとに計画が変わっても、もう一度は呼ばない。ただし、計画の確認で、課長が計画を退けたとき、または直すよう求めたときは、別である（下の「計画の承認の求め方」）。両方との往復が終わったら、`analysis_brief.json` のいまの中身が、最終の計画書になる。

PM は、mayor の意見（MayorCheck）と、econometrician の指摘書（AnalysisReview）を、要約したり、弱めたりせずに、受け取ったままの形で渡す。

#### mayor が読む回

1. mayor との往復の回数を一つ進め、`at_cap`（この回が、mayor との往復の最後かどうか）を読む。

   ```bash
   bash "$LAYER_DIR/tools/run" round_counter.py increment \
     --state-file "$OUTPUT_DIR/.mayor_design_round_state.json"
   ```

   出力される JSON（`{"round": N, "max_rounds": M, "at_cap": bool}`）を読み取る。続けて、この回の区切りを、計測の記録に残す（N には、読み取った `round` の値を入れる）。

   ```bash
   bash "$LAYER_DIR/tools/run" phase_timer.py mark --label "mayor_design_round_N" --file "$OUTPUT_DIR/.phase_timing.jsonl"
   ```

2. Agent で mayor を呼び、首長チェックを依頼する。渡すのは、計画書と要件のまとめの場所（`brief_path` と `requirements_path`）と、`is_final_round`（`at_cap` の値をそのまま写す）である。mayor は、これらを Read で読む。`actionability_definition` は、要件のまとめの中にある。mayor の 2 回目からは、前の回の mayor の意見も付ける。その意見に analysis-designer が答えているときは、答え（DesignResponse）も付ける。econometrician がすでに計画を読んでいるときは、econometrician の直近の指摘書と、それへの analysis-designer の答え（DesignResponse）も付ける。PM は、MayorCheck（形は `agents_ICD/schemas/mayor-check.json` が定める。項目は `action_required`、`feasibility_assessment`、`comments`、`overall_note`）を受け取り、受け取ったままの形で `$OUTPUT_DIR/design_review_mayor_r{N}.json` に Write で保存する（N はこの回の番号）。分析を終えたあとに、設計の段階での意見をたどれるようにするためである。

3. `action_required` が false のとき：mayor との往復を終える。この回は、analysis-designer を呼ばない。

4. `action_required` が true のとき：Agent で analysis-designer を呼び、`step: "revise"` の依頼を、`answer_to` を `"mayor"` にして渡す。渡すのは、計画書の場所、今回の MayorCheck、要件のまとめ、データ検査の結果、列ごとの集計値の場所、`is_final_round`（`at_cap` の値をそのまま写す）である。econometrician がすでに計画を読んでいるときは、econometrician の直近の指摘書も付ける。PM は、DesignResponse を受け取り、`changes` を `$OUTPUT_DIR/.design_changes_mayor_r<N>.json` に Write で保存して（N はこの回の番号）、「econometrician が読む回」の 3. と同じやり方で、計画書に当てる。mayor への答えでは、PM は、`verdict` を使わない。

5. `at_cap` が true のとき：mayor との往復を終える。4. を行ったうえで終えたときは、mayor が、直すことは無いと返さないまま、往復が終わったことになる。PM は、この回の MayorCheck と、それへの analysis-designer の答え（`revision_notes`）を、計画の確認で課長に示す。

mayor の呼び出しの前後に、`task-start` と `task-end`（`--task "mayor_check"`）を打ってよい。打つかどうかは任意で、失敗しても先へ進む。打ち方は、分析実行で data-scientist がタスクを計測するときと同じである。計測に手間をかけすぎない。

#### econometrician が読む回

1. econometrician との往復の回数（ラウンド）を一つ進め、`at_cap`（このラウンドが、econometrician との往復の最後かどうか）を読む。

   ```bash
   bash "$LAYER_DIR/tools/run" round_counter.py increment \
     --state-file "$OUTPUT_DIR/.design_round_state.json"
   ```

   出力される JSON（`{"round": N, "max_rounds": M, "at_cap": bool}`）を読み取る。続けて、このラウンドの区切りを、計測の記録に残す（N には、読み取った `round` の値を入れる）。

   ```bash
   bash "$LAYER_DIR/tools/run" phase_timer.py mark --label "design_round_N" --file "$OUTPUT_DIR/.phase_timing.jsonl"
   ```

2. Agent で econometrician を呼び、計画の審査を依頼する。渡すのは、計画書、要件のまとめ、データ検査の結果、列ごとの集計値の四つの場所と、`is_final_round`（`at_cap` の値をそのまま写す）である。2 ラウンド目からは、前のラウンドの指摘書（AnalysisReview）と、それに対して analysis-designer が返した変更点の一覧（`changes`）も付ける。econometrician は、まず、前の指摘への対応が十分かを確かめる。mayor がすでに計画を読んでいるときは、mayor の直近の意見も付ける。その意見に analysis-designer が答えているときは、答え（DesignResponse）も付ける。PM は、指摘書を受け取り、受け取ったままの形で `$OUTPUT_DIR/design_review_r{N}.json` に Write で保存する（N はこのラウンドの番号）。結果検証の `verification_review_r{N}.json` と同じく、分析を終えたあとに、設計への指摘をたどれるようにするためである。

3. Agent で analysis-designer を呼び、`step: "revise"` の依頼を、`answer_to` を `"econometrician"` にして渡す。渡すのは、計画書の場所、今回の指摘書、要件のまとめ、データ検査の結果、列ごとの集計値の場所、`is_final_round`（`at_cap` の値をそのまま写す）である。mayor がすでに計画を読んでいるときは、mayor の直近の意見も付ける。PM は、DesignResponse（判定の `verdict`、変更点の一覧の `changes`、改訂の要旨の `revision_notes`）を受け取る。計画書の全体は返ってこない。PM は、受け取った `changes` を `$OUTPUT_DIR/.design_changes_r<N>.json` に Write で保存し（N はこのラウンドの番号）、次のコマンドで計画書に当てる。

   ```bash
   bash "$LAYER_DIR/tools/run" apply_brief_changes.py \
     --brief "$OUTPUT_DIR/analysis_brief.json" \
     --changes "$OUTPUT_DIR/.design_changes_r<N>.json"
   ```

   終了番号の意味と、そのあとの扱いは、次のとおりである。

   - 0：変更を当てた。
   - 1：変更を断られた。PM は、画面に出た理由をそのまま analysis-designer に返し、同じラウンドの中で、一度だけ書き直しを求める。ラウンドの回数は進めない。書き直したものも断られたら、止まって、理由を課長に示す。
   - 2：道具が動かなかった。止まって、原因を課長に示す（`CLAUDE.md` → 「動かすときの約束」のとおり）。

   `changes` が空のラウンドでも、この保存とコマンドの実行は省かない。そのときは、計画書は何も変わらず、様式の確認だけが行われる。

4. econometrician との往復を終えるかどうかを、次のとおりに決める。
   - DesignResponse の `verdict` が `done` のとき：econometrician との往復を終える。
   - `at_cap` が true のとき（最後のラウンドを終えたとき）：econometrician との往復を終える。`verdict` が `done` でなくても、終える。
   - それ以外のとき：econometrician との往復を続ける。

5. 最終ラウンドの決まり：`at_cap` が true のとき、PM は、econometrician と analysis-designer の両方に、これが econometrician との往復の最後のラウンドであることを伝える。伝える中身は、「このあとのラウンドは無いので、このラウンドで承認できる状態に仕上げること。analysis-designer は `verdict: "done"` を返すこと」である。

両方との往復が終わったら、分析設計の計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py end --phase "design" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

### 手で置く外部データの予告

確定した計画書の `external_data` に `manual` 型（課長が自分でダウンロードして置く外部データ）が含まれるときだけ行う。設計が確定した時点で、PM は、手で取得する必要がある外部データを、課長に前もって知らせる。前処理の初めに行う取得（`fetch_external.py` を動かし、課長にファイルを置いてもらう手順。`playbooks/external_data.md` → 「取得」）を待たずに、課長が、ダウンロードだけを先に始められるようにするためである。

置き場所のフォルダは、この時点ではまだ無い。フォルダを作るのは、このあとの `fetch_external.py` である。フォルダの場所は、「取得」で使う文面で伝えるので、ここでは伝えない。場所を推測して伝えることもしない。知らせる文面は次のとおりである。

```
【手動配置が必要になるソースのお知らせ（先読み）】
- 対象ソース: [manual 型の source_name を列挙]
- 取得手順の先読み: [各ソースの manual_instructions の要点を1行ずつ]
- いまダウンロードだけ先に始めていただけます。保存名は自由です（リネーム不要）。
- 配置先フォルダはこの直後にご案内します（フォルダはツールが作成します）。
```

## 5. 前処理

この工程では、計画の確認の前に、前処理を一度だけ行い、計画書に書かれた分析の表（`analysis_tables`）を、表の CSV から作る。分析の表は、`$OUTPUT_DIR/analysis_tables/<分析の表の名前>.csv` に保存される。分析のタスクは、それぞれ、計画書で決めた一つの分析の表を読む。さらに、課長が承認しようとしている変数が、前処理のあとに分析に使える状態かを、`check_survival.py` で、分析の表ごとに機械的に検査し、その結果を計画の確認で課長に示す。PM は、マスキングも前処理も、自分では行わない。前処理を受け持つのは data-analyst である。

data-analyst に前処理を依頼するより前に、前処理の計測を始める（計測が失敗しても止まらず、終了番号にかかわらず先へ進む）。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py start --phase "preprocess" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

計画書は、分析設計で `$OUTPUT_DIR/analysis_brief.json` に保存してある（`check_survival.py` は、`--brief` でこのファイルを読む）。ここで改めて書き出すことはしない。

### 外部データの作業

計測を始めたら、data-analyst に前処理を依頼する前に、条件に応じて外部データの作業を行う。計画書の `external_data` が空か、無いときは、外部データの作業をすべて飛ばし、下の「前処理の依頼」へ進む（このときは、依頼に `external_merges` を付けない）。計画書の `external_data` が空でないときは、`playbooks/external_data.md` の「取得」「外部ファイルの構造把握」「外部列名の解決」に従って、外部データの取得、構造の把握、列名の解決を行う。

### 前処理の依頼

PM は、data-analyst に、`request_type` が `preprocess` の依頼を渡す。計画書とデータ検査の結果は、中身ではなく、ファイルの場所で渡す。計画書の `external_data` に `merge`（結合）のエントリがあれば、「外部列名の解決」で組み立てた `external_merges` を付ける。`reference`（参照）のエントリがあれば、`external_references` を付ける。当てはまらない欄は付けない。依頼の形は次のとおりである。

```json
{
  "request_type": "preprocess",
  "brief_path": "<$OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "data_audit_path": "<$OUTPUT_DIR/data_audit.json の絶対パス>",
  "external_merges": [ "...「外部列名の解決」の仕様（merge エントリがあるときのみ）..." ],
  "external_references": [ "...（reference エントリがあるときのみ）..." ]
}
```

`external_references` の組み立て方と、data-scientist が参照値を取り出す手順は、`playbooks/external_data.md` → 「参照値の抽出」を読んで確かめる。

data-analyst は、依頼を受けると、次の順に進める。この順序により、分析の表と派生列は、マスキングの前に作られる。

1. data-scientist に依頼して、すべての分析の表を、派生列を含めて作らせる。
2. 分析の表ごとに `mask_pii.py` をかけて、計画書の `pii_columns` のうち、その表にある列だけをマスキングし、マスキングしたあとの表を `$OUTPUT_DIR/analysis_tables` に書く。マスキングする列が無い表にも `mask_pii.py` をかけて、値を変えずに写す。
3. できあがった分析の表に、`check_survival.py` をかける。

data-analyst が返すのは、`{ "analysis_tables_dir": "<絶対パス>", "survival_result": { "overall_status": <str>, "tables": [...], "results": [...] }, "reference_values_path": "<絶対パス・参照値を抽出したときのみ>" }` である。`results` の各項目の `table` には、その変数がある分析の表の名前が入る。`overall_status` は、次の三つのどれかである。

- `all_usable`：すべての変数が `ok` である。
- `needs_resolution`：`not_found` があり、`degenerate` は無い。
- `has_degenerate`：`degenerate` が一つ以上ある。

`results` の各項目の `status` も、次の三つのどれかである。

- `ok`：分析に使える。
- `degenerate`：列はあるが、欠損を除いた値の種類が 2 未満で、分析に使えない。
- `not_found`：列が見つからない。

依頼に `external_merges` を付けたときは、data-analyst は、同じ前処理の依頼の中で、data-scientist に外部データを結合させる。結合する先は、`external_merges` のエントリごとに書かれた分析の表（`analysis_table`）である。結合は、その分析の表を作り、派生列を加えたあとに行う。派生列のあとにするのは、結合のキーそのものが派生列であることがあるためである。結合は左結合に限り、`validate="m:1"`（外部データの側で、キーが重なっていないことを確かめる指定）を付け、列名を付け替えてから結合する。そのあとのマスキング、`check_survival.py` による検査、下の「列名の解決」は、外部データを使わない場合と同じである。

結合した外部データの列は、それを使うタスクの `target_variables` に含まれるので、`check_survival.py` の検査の対象に自然に入る。結合できなかった行では、その列の値が欠損（NaN）になり、結合できた割合は、`check_survival.py` が数えた値で分かる。data-scientist や data-analyst が自分で報告する値ではなく、プログラムが数えた値を使う。

data-analyst が `survival_result` を返したら、下の「列名の解決」より前に、前処理の計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py end --phase "preprocess" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

### 列名の解決

`survival_result` が `needs_resolution`（`not_found` があり、`degenerate` は無い）のときに行う。これは、PM がその場の機転で行うことではなく、この文書が定める工程である。

列名のあいまいな照合は、プログラムに入れない。プログラムで機械的に確かめるのは、列名が完全に一致するかどうかという、形式的なことだけにする。似た名前の列が同じものを指すかどうかは判断であり、その判断は PM が行う、という線引きに従う。その代わりに、PM の判断を、次の決まった手順にしておく。

1. `not_found` になった変数ごとに、`check_survival.py` が出した、その分析の表の列名（`tables` の `columns`）と照らし合わせ、正しい列名に書き換える変更点の一覧を、PM が自分で作る。`task_changes` で、その分析の表を読むタスクの `target_variables` を書き換える。`reason` には、「列名の解決」という言葉と、誤っていた表記と正しい列名を書く。設計の中身は変えず、列名の表記だけを直す。
2. 作った一覧を `$OUTPUT_DIR/.design_changes_columns.json` に Write で保存し、計画書に当ててから、`check_survival.py` をもう一度動かす。

   ```bash
   bash "$LAYER_DIR/tools/run" apply_brief_changes.py \
     --brief "$OUTPUT_DIR/analysis_brief.json" \
     --changes "$OUTPUT_DIR/.design_changes_columns.json"
   bash "$LAYER_DIR/tools/run" check_survival.py \
     --tables-dir "$OUTPUT_DIR/analysis_tables" \
     --brief "$OUTPUT_DIR/analysis_brief.json"
   ```

   変更を断られたら、画面に出た理由に従って、一覧を直す（この一覧は、PM が自分で書いたものである）。直せないときは、止まって、課長に示す。前処理を作り直す必要は無い。変わるのは計画書の変数名だけなので、data-analyst に依頼し直さず、`check_survival.py` による検査だけをやり直せばよい。ただし、派生列の名前そのものが変わるときは、「前処理の依頼」からやり直す。
3. やり直した検査で `all_usable` になったこと（または `not_found` が無くなったこと）を確かめてから、計画の確認へ進む。
4. 列名を解決しても残る `not_found`（その列が本当に無い）や、解決した結果として現れた `degenerate` は、伏せずに、計画の確認で課長に示す。

この工程は、見つからない列を PM がその場の判断で取り繕うのをやめ、決まった手順で列名を解決するためのものである。誰も気づかないうちに分析の質が落ちることを防ぐ。

## 6. 計画の確認（ゲート）

PM は、課長に、計画書と、課長が承認しようとしている変数が前処理のあとに分析に使える状態かどうかを示す。課長には、「生存」「潰れた」のような、このツールの中だけで使う言葉を使わず、承認した変数が前処理を経て分析に使える状態かどうかを、平易な日本語で示す。`needs_resolution` は、PM が「前処理」の「列名の解決」で済ませておく状態なので、課長には、解決したあとの状態（ふつうは「すべて分析に使えます」）を示す。示す形は次のとおりである。

```
【分析ブリーフ】
- 政策課題: [policy_question]
- 実施する分析（優先順）:
  1. [task.name] — [task.method] — [task.rationale] — 読む表：[task.analysis_table] — 結果が根拠となる範囲：[claim_ceiling を言葉にしたもの]
  2. [task.name] — [task.method] — [task.rationale] — 読む表：[task.analysis_table] — 結果が根拠となる範囲：[claim_ceiling を言葉にしたもの]
- 分析に使う表:
  - [name] — 1 行が表すもの：[row_unit] — もとにした表：[sources] — 作り方：[how] — 行数：[n_rows]
    使う変数：[この表を読むタスクの target_variables]
- 個人情報列（除外）: [pii_columns]
- 設計の経緯: [mayor と econometrician が、それぞれ何回読んだか / 主な改訂点]
- 首長の意見のうち、残ったもの（mayor が、直すことは無いと返さないまま往復が終わったときのみ）:
  - [mayor の指摘] — [analysis-designer の答え]
- 要件の確認で確かめた問いのうち、計画に入れなかったもの（あるときのみ）:
  - [問い] — [計画に入れなかった理由]

【承認変数が分析に使えるかの確認（前処理後）】
- all_usable（列名解決後も含む）:
  「承認いただいた変数は、すべて分析に使える状態です。」
  （列名の食い違いを内部で解決した場合は補足程度に留めてよい——名前解決の内部処理を
    人間に見せる必要はない。）
- has_degenerate（degenerate あり——本物の問題）:
  「一部の変数は、データ上ひとつの値しかない（または回答が無い）ため、分析に使えません。」
  と平易に説明し、対象変数を列挙する：
  - [variable] — データ上ひとつの値しかない／回答が無いため分析に使えない
- つないだ表の一部で値が欠けている変数（missing_in があるときのみ）:
  「次の変数は、表をつないだときに、一部の表から来た行で、値がすべて欠けています。」と説明し、列挙する：
  - [variable] — [missing_in の表の名前] から来た行で、値がすべて欠けている

【外部データ】（external_data が非空のときのみ）
- [source_name]（提供: [provider]）
  - 取得: [direct_url → URL・取得日時 ／ manual → 人間が配置・検証済み（採用ファイル名）]（manifest より）
  - 出典・利用条件: [usage_terms]
  - 結合できた件数: [分析計画で使う列名] — [non_null_count] / [n_rows] 件
    （行結合したソースのみ。比較用の基準値として使うソースには結合件数は無い）
  - 形式の注記（manifest の format_mismatch が非 null のときのみ）:
    「想定は [expected_format] 形式でしたが、配置されたファイルは [実際の拡張子] 形式でした。
      そのまま読み込んでいます。」（情報提示のみ——**ブロックしない**）

【比較に使う参考値】（参照値を抽出したときのみ・reference_values.json から転記）
- 参考：[値の名前] [値]（[出典]・[時点]）
  例：「参考：全国の若年人口比率 12.3%（住民基本台帳・令和7年）」
- 時点や粒度が手元データとずれている場合はその場で一言添える
  例：「※ 全国値は令和2年時点です（今回の調査は令和7年）。」
- どの分析で使うかを平易に1行
  例：「この値は『年代別の定住意向』の比較基準として使います。」
- 値・出典・時点は `reference_values.json` から**機械的に転記**する（推測しない・丸めない）。
  JSON そのものやモード名（内部語彙）は人間に見せない。
- 取得できなかった・未解決のソースがある場合:
  - [source_name] — [理由：許可リスト外／ファイル未配置／フォルダ内にファイルが複数／
    列が特定できない 等]
    影響する変数: [...] ／ 影響するタスク: [target_variables に当該変数を含む task 名]
  - 選択肢: (1) ファイルを手動入手して、案内したドロップフォルダ（manifest の path）の直下に
                1つだけ置き、この工程を再実行
            (2) 外部データなしの設計に改訂（却下 → 改訂の往復）
            (3) 中断
```

### 結果が根拠となる範囲の示し方

タスクごとに、`claim_ceiling` の値を、次の言葉に置き換えて示す。値の英語の名前は、課長に示さない。

- `descriptive`：記述まで（分布や水準を示す）
- `correlation_only`：関連まで（二つのことの間に関係があるかを示す。一方が他方の原因かどうかは示さない）
- `causal_evidence`：因果まで（施策に効果があったかを示す）

課長は、計画と一緒に、この範囲を承認する。

### 外部データの示し方

計画書の `external_data` が空でないときだけ、上の【外部データ】の節を加える（空のときと、`external_data` が無いときは、節ごと省く）。結合できた件数は、`survival_result` にある、外部データの列の `non_null_count` と、その列がある分析の表の行数（`tables` の `n_rows`）から、機械的に写す。data-scientist や data-analyst が自分で報告した値ではなく、プログラムが数えた値を使う。

「取得」で、PM が自分の判断で解決することも、その外部データの扱いを変えて進めることもしなかった取得の失敗と、解決できなかった列は、ここで理由を付けて課長に示す。設計は変えない。もう一度取得するか、手元のデータだけを使う設計に改訂するか、中断するかは、課長がゲートで選ぶ。

`manual` 型の取得の失敗の理由は、`manual_file_missing`（フォルダにファイルが無い）と `manual_multiple_files`（フォルダの直下にファイルが複数あり、どれを使うかを推測しない）の二つである。どちらも、平易な日本語に置き換えて示す。採用した `manual` 型のファイルの `format_mismatch` が null でないときは、上の文面のとおり、平易な日本語で一言書き添える。これは知らせるだけで、先へ進むことは止めない。ファイルの読み込みは、拡張子ではなく、`external_merges` の `format` に従う。

### 分析に使えない変数の示し方

`has_degenerate` のときは、分析に使えない変数と、その理由を、必ず課長に示す。伏せない。これは、列名の解決では直らない、本当の問題である（`CLAUDE.md` → 「動かすときの約束」）。課長は、そのまま承認してもよいし、分析設計に差し戻してもよい。差し戻すときは、下の「計画の承認の求め方」にある、課長が計画を退けたときの手順で、分析設計の「改訂の往復」へ戻す。

### つないだ表の一部で値が欠けている変数の示し方

縦につないだ分析の表では、`check_survival.py` が、もとにする表ごとに、その表から来た行で値がすべて欠けている変数を探し、`missing_in` に挙げる。年度ごとの表をつなぐときに列の対応を取り違えると、このような変数が出る。その年度の調査に、その問いが無かったときも出る。PM は、`missing_in` がある変数を、伏せずに課長に示し、年度などで比べる分析の結果に響くことを、一言添える。課長は、そのまま承認してもよいし、分析設計に差し戻してもよい。差し戻すときの手順は、分析に使えない変数のときと同じである。

### 計画に入れなかった問いの示し方

PM は、要件のまとめの `analysis_questions` の問いを、計画書の仮説の一覧（`hypotheses`）と照らす。計画のタスクに結び付いていない問いがあるときだけ、上の【分析ブリーフ】に、「要件の確認で確かめた問いのうち、計画に入れなかったもの」の項目を加え、その問いと、仮説の一覧に書かれた理由（`excluded_reason`）を示す。計画のタスクに結び付いていない問いとは、仮説の一覧に書かれていない問いと、`tasks` に、計画にあるタスクの名前が一つも無い問いである。理由が書かれていない問いについては、理由が書かれていないことを、そのまま示す。課長が要件の確認で確かめた問いが、課長に知らせないまま、計画から落ちることを防ぐためである。

逆に、実施する分析の中に、課長が挙げた問いに直接は当たらないものがあるときは、PM は、その分析が、課長の依頼には無く、分析チームが加えたものであることを、一言添えるとよい。課長が、頼んでいない分析を計画の中に見て、戸惑わないようにするためである。伝え方は、PM に任せる。

仮説の一覧のほかの項目は、課長に尋ねられたときに示す。PM は、課長に、仮説の承認を求めない。

### 計画の承認の求め方

課長に示す直前に、ゲートの計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-open --gate "plan" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

このゲートでは、課長の承認を得るまで、分析実行のために data-analyst を呼ばない。PM は、課長に「この分析計画で進めてよいですか？（分析に使えない変数があればご確認ください）」と尋ねる。次のサイクルでの、このゲートの進め方は、「計画の確認と結果の確認の進め方」が定める。

- 課長が承認したとき：ゲートの計測を終え（下のコマンド）、分析実行の最初の行動として、分析実行の計測を始める（data-analyst に依頼する前に始める）。
- 課長が計画を退けたとき、または直すよう求めたとき：分析設計の計測を始め直し（`phase_timer.py start --phase "design"`）、分析設計の「改訂の往復」へ戻って計画書を直す。戻ったあとは、まず、econometrician との往復を、終わっていないものとして、続きから行う（「econometrician が読む回」）。課長の求めは、この中で、analysis-designer が計画に入れる。mayor にもう一度読んでもらうかどうかは、PM が、課長の求めの中身から判断する。政策の問いや、分析から何を示すかに関わる、大きな直しのときは、econometrician が読む回のあとに、mayor との往復も、続きから行う。回数の記録は、初期化し直さない。回数がすでに上限に達している役は、1 回だけ計画を読み、その回が最後の回になる。PM は、戻ったあとの依頼のすべてに、課長の求めを、言い換えずに付ける（`kacho_request`）。そのあと、前処理を初めからやり直す。

課長が答えたら、次のことをする前に、ゲートの計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-close --gate "plan" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

## 7. 分析実行

計画の確認で承認を受けたら、最初に、どの役への依頼よりも前に、分析実行の計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py start --phase "execution" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

PM は、承認された計画で、data-analyst に `request_type` が `execute` の依頼を渡す。計画書とデータ検査の結果は、中身ではなく、ファイルの場所で渡す。data-analyst は、呼ばれるたびに新しく起動するので、データ検査の結果を覚えていない。データ検査の結果を次の依頼に持ち越すのは、PM ではなく、ファイルである。data-analyst は、`data_audit.json` を Read で読み、AnalysisOutput の必須の欄 `data_audit` に写す（懸念ありとして扱う案件ではデータ監査の結果、懸念なしの案件では `profile_data.py` の出力である。どちらも、要件整理で保存してある）。依頼の形は次のとおりである。

```json
{
  "request_type": "execute",
  "brief_path": "<$OUTPUT_DIR/analysis_brief.json の絶対パス>",
  "data_audit_path": "<$OUTPUT_DIR/data_audit.json の絶対パス>",
  "reference_values_path": "<前処理で受け取った絶対パス・参照値があるときのみ>"
}
```

参照値を取り出した案件では、前処理で data-analyst が返した `reference_values_path` を、そのまま依頼に入れる。ほかの受け渡しと同じく、機械的に写し、自分で組み立てない。data-analyst は、これを、`external_refs` が空でないタスクにだけ、`REFERENCE_VALUES:` のマーカーで data-scientist に渡す（`agents_ICD/pipeline_ICD.md` → 「マーカー規約」）。参照値が無い案件では、この欄そのものを付けない。

前処理は済んでいるので、data-analyst は、互いの結果を使わないタスクを、data-scientist に同時に依頼する。どのタスクも、前処理で作った分析の表のうち、計画書で決めた一つを読むだけで、ここでマスキングや派生列の作り直しはしない。data-analyst は、依頼したタスクの名前を控えて、同じタスクを二度依頼しない（詳しくは `.claude/agents/data-analyst.md` が定める）。data-analyst は、AnalysisOutput を `$OUTPUT_DIR/analysis_output.json` に保存し、保存先のパスと、次の要点を返す。JSON の全体は返さない。

- 各タスクの発見（`key_finding`）を平易に書いた文と、結果が根拠となる範囲（`causation_claim`）
- 実行できなかったタスク（`skipped_tasks`）
- 重大な指摘があるかどうか（`has_critical_issues`）

data-analyst が返したら、すぐに、結果検証や結果の確認より前に、分析実行の計測を終える。ゲートで課長が考える時間が、分析実行の時間に入らないようにするためである。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py end --phase "execution" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

## 8. 結果検証

PM は、data-analyst から、保存先のパスと要点を受け取る。report-writer に回す前に、まずプログラムによる確認を行い、続いて、econometrician による結果の審査の往復を行う。分析設計の econometrician は計画しか見ておらず、`lint_results.py` が行うのは、決まった言い回しの照合と、統計量の載せ漏れの確認だけである。実行の結果を統計の専門家が見るのは、この工程だけである。

### プログラムによる確認

1. `skipped_tasks` を確かめ、実行できなかったタスクを課長に知らせる。
2. `has_critical_issues` を確かめる。true なら、`severity` が `critical` の `validity_notes` を、すべて課長に示す。課長の了承を得るまで、先へ進まない。
3. `lint_results.py` を動かす。

   ```bash
   bash "$LAYER_DIR/tools/run" lint_results.py \
     --analysis-output "$OUTPUT_DIR/analysis_output.json"
   ```

### 結果検証で守ること

結果検証で行えるのは、次の五つだけである。誤りを直すこと、主張を弱めること、追加の確認をすること、次に何をすれば確かなことが言えるかを示すこと、印を付けて探索的な分析を加えることである。計画にあった分析（確かめるための分析）の主張を、結果を見たあとに強めることは、どんな理由があっても行わない。根拠となる範囲を広げることも、これにあたる。結果を見たあとに主張を強めることと、納得のいく数字が出るまで切り口を変えて分析を繰り返すことは、統計でしてはいけないことである（`rules/statistical-integrity.md` → 「結果を見たあとにしてはいけないこと」）。結果検証を、その入口にしない。依頼と返答の形は、`agents_ICD/verification_ICD.md` が定める。

計画の確認で課長が承認した計画書（`analysis_brief.json`）は、何を調べるかを前もって決めた記録である。結果検証では書き換えない。探索的なタスクの仕様は、analysis-designer が VerificationResponse に載せ、その結果は、data-analyst が印を付けて AnalysisOutput に載せる。

econometrician は指摘書を返すだけ、analysis-designer は判断を返すだけで、どちらもファイルに触らない。AnalysisOutput を書き換えるのは、それを組み立てた data-analyst だけである。PM は、依頼と返答を取り次ぎ、道具を動かすだけである（成果物の扱いは `playbooks/pm.md` → 「成果物の扱い」が定める）。

### 往復の前の結果の写し

往復を始める前に、必ず行う。あとで `check_result_lock.py` が照合するときに比べる相手を、取っておくためである。PM は、data-analyst が保存した `analysis_output.json` を写す。PM は、中身を書き換えない。

```bash
cp "$OUTPUT_DIR/analysis_output.json" "$OUTPUT_DIR/.verification_baseline.json"
```

写したら、すぐに、結果検証の計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py start --phase "verification" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

続けて、`check_result_lock.py` を一度動かし、結果が、承認された計画の範囲を超えていないかを確かめる。往復の中では、修正の反映が無いと、この道具は動かないためである。

```bash
bash "$LAYER_DIR/tools/run" check_result_lock.py \
  --baseline "$OUTPUT_DIR/.verification_baseline.json" \
  --current "$OUTPUT_DIR/analysis_output.json" \
  --brief "$OUTPUT_DIR/analysis_brief.json"
```

終了番号のあとの扱いは、「審査の往復」の 7. と同じである。

### ラウンドの回数の初期化（結果検証）

結果検証では、`round_counter.py` が、ラウンドの回数を、分析設計とは別の状態ファイルに記録する。ラウンドの上限は、案件を始めたときに `config.json` から案件フォルダに写した `verification_max_rounds` の値である（「案件フォルダの作成」）。`round_counter.py` には、`--state-file` で状態ファイルを渡す。分析設計の `.design_round_state.json` を上書きしない。

```bash
bash "$LAYER_DIR/tools/run" round_counter.py \
  init --phase verification --state-file "$OUTPUT_DIR/.verification_round_state.json"
```

`round_counter.py` が失敗したときの扱いは、分析設計と同じである（「`round_counter.py` が失敗したときの扱い」）。失敗をなかったことにせず、状態ファイルを自分で書かない（`CLAUDE.md` → 「動かすときの約束」）。

### 審査の往復

各ラウンドは、PM が次の順に取り次ぐ。

1. ラウンドの回数を一つ進め、`at_cap` を読む。読んだ値は、このラウンドの依頼の `is_final_round` に写す。

   ```bash
   bash "$LAYER_DIR/tools/run" round_counter.py \
     increment --state-file "$OUTPUT_DIR/.verification_round_state.json"
   ```

2. Agent で econometrician を呼び、`step: "results_review"` の依頼を渡す（形は `agents_ICD/verification_ICD.md` → 「結果の審査の依頼」が定める）。依頼には、`brief_path`、`analysis_output_path`、`data_audit_path`、`lint_results.py` の指摘の要約、`reference_values_path`（参照値があるときだけ）を入れる。大きな JSON は、ファイルの場所で渡す。PM は、指摘書（AnalysisReview）を受け取り、`$OUTPUT_DIR/verification_review_r{N}.json` に保存する。

3. 指摘がなく、そのまま通るかを判定する。`must_fix` が一つも無く、analysis-designer に回す提案も無ければ、往復を終え、結果の確認へ進む。

4. `fix_type` の付け忘れが無いかを確かめる。`must_fix` の指摘の中に、`fix_type` の無いものが混ざっていたら、形の上で決まりに反しているので、econometrician に、一度だけ出し直しを求める。五つの型のどれにも当たらない、従うことを強いる指示は、`check_result_lock.py` の照合をすり抜けてしまうためである。

5. Agent で analysis-designer を呼び、`step: "respond_to_results_review"` の依頼を渡す（形は `agents_ICD/verification_ICD.md` → 「対応の依頼」が定める）。渡すのは、指摘書、`analysis_output_path`、`brief_path` である。次のサイクルでは、`previous_cycle_dirs` も渡す（「次のサイクル」）。PM は、VerificationResponse を受け取り、`$OUTPUT_DIR/verification_response_r{N}.json` に保存する。`action` が `push_back`（analysis-designer が指摘に反論した）のものは、記録しておく。これは、解決していない `must_fix` として、結果の確認で、両方の言い分を並べて示す。

6. 当てるべき対応（受け入れられた `must_fix` と、探索的なタスクの追加）があるときは、Agent で data-analyst を呼び、`request_type` が `revise_output` の依頼を渡す（形は `agents_ICD/verification_ICD.md` → 「修正の反映の依頼」が定める）。data-analyst は、再実行が要るタスクを data-scientist に依頼し、AnalysisOutput を組み立て直して同じ場所に保存し、保存先のパスと、更新後の要点を返す。

7. data-analyst から修正の反映（`revise_output`）の返答が来るたびに、`check_result_lock.py` で照合する。

   ```bash
   bash "$LAYER_DIR/tools/run" check_result_lock.py \
     --baseline "$OUTPUT_DIR/.verification_baseline.json" \
     --current "$OUTPUT_DIR/analysis_output.json" \
     --brief "$OUTPUT_DIR/analysis_brief.json"
   ```

   終了番号の意味と、そのあとの扱いは、次のとおりである。

   - 0：照合に通った。
   - 1：決まりに反するものが見つかった。止まって、道具が出した違反の行を、そのまま課長に示す。PM が自分で結果のファイルを直して通そうとしない（`CLAUDE.md` → 「動かすときの約束」）。照合の決まりそのものが誤っていると示せる場合だけ、そのことを添えて、課長の判断を仰ぐ。
   - 2：道具が処理できなかった（ファイルが無い、読み込んだ JSON が壊れている、など。原因は、道具が画面に出した説明に書いてある）。止まって、原因を課長に示す。

8. 往復を終えるかどうかを、次のとおりに決める。
   - VerificationResponse の `verdict` が `done` のとき：往復を終える。
   - `at_cap` が true のとき（最後のラウンドを終えたとき）：往復を終える。
   - それ以外のとき：1.（ラウンドの回数を一つ進める）に戻り、次のラウンドに進む。

結果の確認で承認を受けたあとに、この往復をもう一度始めない。

前処理のやり直しが要る修正（派生列の作り方の誤りなど）は、この往復では扱わない。そうした `must_fix` は、解決していないものとして、結果の確認で課長に示す。伏せない。課長は、結果の確認で承認せず、分析設計へ差し戻すことができる。

往復を終えたら、結果の確認でゲートの計測を始める（`gate-open`）より前に、結果検証の計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py end --phase "verification" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

## 9. 結果の確認（ゲート）

PM は、data-analyst が返した要点（各タスクの発見と、結果が根拠となる範囲、実行できなかったタスク、重大な指摘の有無。修正の反映があったときは、最新のもの）をもとに、発見を平易な日本語でまとめる。あわせて、結果検証の結果を、平易な言葉で一行ずつ添える。添えるのは、当てはまるものだけである。`fix_type`、`must_fix`、`origin`、`causation_claim` などは、このツールの中だけで使う言葉なので、課長には出さず、何がどうなったかだけを示す。示す形は次のとおりである。

```
【専門家による結果検証】
- 指摘なし（クリーン通過時はこの一行のみ）
- 検証により表現を弱めた項目: [task名を平易に]
- 検証で見つかった誤りを修正し再実行した項目: [...]
- 頑健性の確認を行った項目: [...]（結論は維持／表現を弱めました）
- 検証の過程で追加した探索的分析: [...]
  （仮説生成として扱います。不要なら削除を指示してください）
- 専門家と設計者で見解が分かれた点: [...]（両論を併記します）
- 今回の仕組みでは対応できない指摘: [...]
  （対応するには設計からやり直しが必要です）
```

見解が分かれた点（analysis-designer が `push_back` で反論した指摘）は、どちらかに寄せず、両方の言い分を並べて示し、課長に決めてもらう。

### 結果の承認の求め方

課長に示す直前に、ゲートの計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-open --gate "results" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

このゲートでは、課長の承認を得るまで、レポート作成へ進まない。PM は、課長に「この結果でレポート作成に進んでよいですか？」と尋ねる。課長が、追加の分析を求めたときは、PM は、その求めを控えておき、最終確認で、続けて調べられることに加える（「続けて調べられることの示し方」）。課長が承認したら、ゲートの計測を終え（下のコマンド）、レポート作成の最初の行動として、レポート作成の計測を始める（ReportSpec を組み立てる前に始める）。次のサイクルでの、このゲートの進め方は、「計画の確認と結果の確認の進め方」が定める。

課長が答えたら、次のことをする前に、ゲートの計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-close --gate "results" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

### 探索的なタスクの削除

課長が、探索的なタスクの削除を指示したときに行う。PM は、data-analyst に、`request_type` が `revise_output` で、`delete_tasks` を付けた依頼を渡す（PM は、結果のファイルを書き換えない）。返答を受けたら、`check_result_lock.py` をもう一度動かしてから、結果の確認を続ける。削除するのは、課長が指示したときだけである。PM の判断で、結果を落とさない。

### 次の一手の持ち越し

`fix_type` が `upgrade_path` の指摘は、今回の結果を変えないが、レポート作成で、ReportSpec の `next_steps` に写す（写し方は `agents_ICD/schemas/report-spec.json` が定める）。

## 10. レポート作成

報告書のファイルを書くのは report-writer であり、書いたものを確かめるのも report-writer である。report-writer は Bash を持ち、data-scientist が図や表のファイル（PNG と CSV）を書くのと同じやり方で、受け取った `output_path`（絶対パス）に、`tools/run` を通した Python のプログラムで本文を書く。同じプログラムの中でファイルを読み戻し、ファイルがあること、文字数、`##` の見出しの数を確かめる。

このやり方をとるのは、Claude Code が、サブエージェントが Write で作る `.md` のファイルのうち、名前が `report`、`summary`、`findings`、`analysis` で始まるものを、中身にかかわらず拒否するためである（`report_draft.md` も `analysis_log.md` も当たる）。拒否しているのは、このツールの仕組みではなく、Claude Code である。Bash から動かす Python による書き込みは拒否されない（実際に動かして確かめてある）。

PM は、報告書を書かず、report-writer が書けなかったときに代わりに書くこともしない。報告書のファイルについて PM が行うのは、下の「返ってきた報告書の確認」で定める、念のための読み戻しだけである。

結果の確認で承認を受けたら、最初に、ReportSpec を組み立てる前に、レポート作成の計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py start --phase "report" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

### ReportSpec の組み立て

PM は、ReportSpec（形は `agents_ICD/schemas/report-spec.json` が定める）を組み立て、report-writer に渡す。

- `analysis_output_path`：`$OUTPUT_DIR/analysis_output.json` の絶対パス（report-writer が Read で読む）。
- `key_message`：いちばん大事な発見（`key_finding`）。data-analyst が返した要点から選ぶ。決められなければ、課長に尋ねる。次のサイクルでは、前のサイクルの報告書（`previous_report_paths` の最後の報告書）のエグゼクティブサマリーを Read で読み、そこに書いてある結論と、このサイクルの要点の中から、報告書の全体で、いちばん大事なものを選ぶ。次のサイクルの報告書は、すべてのサイクルの分析をもとに書く、一つの報告書だからである。
- `municipality_name` と `target_audience`：要件の確認で確かめたもの。
- `output_path`：`"$OUTPUT_DIR/report_draft.md"` を、実値に置き換えた絶対パスで渡す（必ず付ける）。案件フォルダの名前は案件ごとに変わるので、report-writer は、自分では場所を決められない。report-writer は、この値を組み立て直さず、そのまま書き込み先に使う。
- `references`：いずれかのタスクの `rationale` が先行研究を引用しているときだけ付ける。`$OUTPUT_DIR/research_candidates.json` を Read で開き、`prior_findings` から、引用された知見を一字も変えずに写す（要約しない。URL を作らない）。引用が無ければ、欄ごと付けない。次のサイクルでも、このサイクルの計画のタスクについてだけ付ける。前のサイクルの分は、report-writer が、前のサイクルの報告書から引き継ぐ。
- `next_steps`：結果検証の指摘に、`fix_type` が `upgrade_path` のものがあったときだけ付ける。各指摘の `target`、`suggestion`、`rationale` を、`task_name`、`action`、`reason` に写す。無ければ、欄ごと付けない。
- `cycle` と `previous_report_paths`：次のサイクルの報告書でだけ書く。`cycle` には、何サイクル目かを、数で書く。`previous_report_paths` には、前のサイクルの報告書（各サイクルの作業フォルダの `report_draft.md`）の絶対パスを、古い順に、すべて書く。report-writer は、この二つをもとに、1 サイクル目からこのサイクルまでの、すべての分析をもとにした、一つの報告書を書く。前のサイクルの分析結果は、それぞれの報告書と同じフォルダの `analysis_output.json` から読む。1 サイクル目では、どちらも書かない。

次のサイクルでは、PM は、report-writer を呼ぶ前に、次のコマンドで、前のサイクルの報告書に載っている図を、このサイクルの作業フォルダに写す。写す元は、`$CASE_DIR/output/figures` である。report-writer が、前のサイクルの図を、同じファイルのまま、`figures/<ファイル名>` の形で報告書に載せるためである。この形にしておくと、最終承認のあとに、報告書と `figures` を `output` の直下に写しても、図を同じ形で読める。

```bash
set -e
mkdir -p "$OUTPUT_DIR/figures"
for f in "$CASE_DIR/output/figures"/*; do
  [ -f "$f" ] || continue
  b="$(basename "$f")"
  grep -qF "figures/$b" "$CASE_DIR/output/report_draft.md" || continue
  t="$OUTPUT_DIR/figures/$b"
  if [ ! -e "$t" ]; then
    cp "$f" "$t"
  elif [ "$(cksum < "$f")" != "$(cksum < "$t")" ]; then
    echo "前のサイクルの報告書に載っている図と同じ名前で、中身の違う図があります: $b"
    exit 1
  fi
done
```

コマンドは、前のサイクルの報告書（`$CASE_DIR/output/report_draft.md`）に載っている図だけを写す。載っていない図（課長の指示で削除したタスクの図など）は、写さない。同じ名前で、中身の違う図があるときは、コマンドは、その図を写さずに、0 以外の終了番号で終わる。そのときは、PM は、止まって、画面に出た説明を課長に示す。

### 返ってきた報告書の確認

report-writer は、Bash から動かす Python で、`report_draft.md` を絶対パスの場所に書き、同じプログラムの中で読み戻して確かめてから、ReportDraft（JSON）と本文の両方を返す。ReportDraft の `write_confirmed` は、書き込みと読み戻しの両方が成功したときに `true` になる。PM は、報告書の本文を書かない。返ってきた本文は、下の突き合わせに使う。

report-writer が返したら、PM は、次の順に確かめる。PM は、書き込まず、代わりに書くこともしない。

1. `ReportDraft.write_confirmed` を確かめる。report-writer が自分で行った書き込みと読み戻しが成功していれば、`true` である。
2. 念のため、PM も読み戻す。いまのサイクルの作業フォルダ（`OUTPUT_DIR`）の絶対パスで、`"$OUTPUT_DIR/report_draft.md"` を Read で読み、ファイルがあることを確かめる。
3. 次の点を突き合わせる。
   - 読み戻した本文が、report-writer が返した本文と合っているか
   - `ReportDraft.output_path` が、ReportSpec で渡した絶対パスと同じか
   - `ReportDraft.sections_present` が、ファイルの中の `##` の見出しと合っているか
   - `ReportDraft.word_count` が妥当か
   - `ReportDraft.causation_claims_used` に挙がった各タスクが、data-analyst の要点で、`causation_claim` が `causal_evidence` とされているか（因果の言葉の確認）
4. 読み戻したファイルを、`lint_results.py` で検査する（結果検証と同じ引数に、`--report` を足す）。

   ```bash
   bash "$LAYER_DIR/tools/run" lint_results.py \
     --analysis-output "$OUTPUT_DIR/analysis_output.json" \
     --report "$OUTPUT_DIR/report_draft.md"
   ```

   `--report` を付けると、本文の因果の言い回しを照合する。`causation_claim` が `causal_evidence` でないタスクについての記述に、因果を意味する言い回しが混じっていないかを見る。警告が出たら、伏せずに、当てはまる行をそのまま最終確認で課長に示し、直すかどうかを課長に決めてもらう。PM は、本文を書き換えない（直すときは、report-writer に依頼する）。

   あわせて、本文に、作業の名前（`task_name`）と、PC の中の場所を示す絶対パスが無いかを照合する（`internal_name` の警告）。この警告が出たら、PM は、課長に尋ねずに、Agent で report-writer を呼び、修正を依頼する。最初に渡した ReportSpec に、`internal_name` の警告の行を、そのまま添えて渡す。返ってきたら、この「返ってきた報告書の確認」を、1. からもう一度行う。そこで、また `internal_name` の警告が出たときは、もう依頼せずに、因果の言い回しと同じく、最終確認で課長に示す。首長レビューや課長の求めで直したあとの確認では、あらためて一度まで依頼してよい。
5. すべて問題が無ければ、確認を終える。ReportDraft の `sections_missing` と `causation_claims_used` を確かめてから、課長に示す。
6. `write_confirmed` が `false` のとき、ファイルが無いとき、本文が合わないときは、そのことを最終確認で課長に示す。report-writer が報告したパスと理由（Python での書き込みの失敗、読み戻した内容の不一致など）をそのまま見せ、report-writer が返した本文を、会話の中にそのまま示す。中身を失わないためである。PM は、代わりに書き込まない。書けなかった原因を隠さずに、課長に渡す。

### 首長レビュー

首長レビューは、report-writer が報告書を書き、PM が上の確認（読み戻し）を終えたあと、課長の最終確認の前に行う。mayor が報告書を読んで意見を返し、report-writer がそれに答えて報告書を直し、mayor がもう一度読む。mayor との往復は、mayor が、直すことは無いと返したとき（`action_required` が false）か、回数が上限に達したときに終える。mayor は、「伝わるか」「行動につながるか」を見る役であり、分析が正確かどうかは判断しない。

PM は、mayor の意見を採り入れるかどうかを、自分では決めない。mayor の意見に答えるのは、report-writer である。PM は、mayor の意見と、report-writer の答えを、要約したり弱めたりせずに、相手に渡す。

往復の回数は、`round_counter.py` が、ほかの往復とは別の状態ファイルに記録する。上限は、案件を始めたときに `config.json` から案件フォルダに写した `mayor_report_max_rounds` の値である（「案件フォルダの作成」）。最初に、回数の記録を初期化する。

```bash
bash "$LAYER_DIR/tools/run" round_counter.py \
  init --phase mayor_report --state-file "$OUTPUT_DIR/.mayor_report_round_state.json"
```

`round_counter.py` が失敗したときの扱いは、分析設計と同じである（「`round_counter.py` が失敗したときの扱い」）。失敗をなかったことにせず、状態ファイルを自分で書かない（`CLAUDE.md` → 「動かすときの約束」）。

PM は、次の 1. から 5. を、往復が終わるまで繰り返す。

1. mayor との往復の回数を一つ進める。

   ```bash
   bash "$LAYER_DIR/tools/run" round_counter.py increment \
     --state-file "$OUTPUT_DIR/.mayor_report_round_state.json"
   ```

   出力される JSON（`{"round": N, "max_rounds": M, "at_cap": bool}`）を読み取る。`at_cap` が true のときは、この回が最後の回である。
2. Agent で mayor を呼び、首長レビューを依頼する。渡すのは、報告書の場所（`$OUTPUT_DIR/report_draft.md`）と、要件のまとめの場所（`requirements_path`）と、`is_final_round`（`at_cap` の値をそのまま写す）である。mayor は、報告書と要件のまとめを Read で読む。`target_audience` と `actionability_definition` は、要件のまとめの中にある。mayor の 2 回目からは、前の回の mayor の意見（MayorReview）も付ける。その意見に report-writer が答えているときは、前の回の 4. で保存した答え（`report_response_mayor_r{N-1}.json` の `revision_notes`）も渡す。受け取った MayorReview（形は `agents_ICD/schemas/mayor-review.json` が定める）は、PM が Write で `$OUTPUT_DIR/report_review_mayor_r{N}.json` に保存する（N は回の番号）。
3. `action_required` が false のとき：mayor との往復を終える。この回は、report-writer を呼ばない。
4. `action_required` が true のとき：Agent で report-writer を呼び、修正を依頼する。最初に渡した ReportSpec に、今回の MayorReview の全体を添えて渡す。report-writer は、mayor の指摘の一つ一つに答えて報告書を直し、ReportDraft と本文を返す。指摘への答えは、ReportDraft の `revision_notes` に入っている。PM は、返ってきた ReportDraft を、Write で `$OUTPUT_DIR/report_response_mayor_r{N}.json` に保存し、上の「返ってきた報告書の確認」を、もう一度行う。PM は、報告書を自分では書き換えない（`playbooks/pm.md` → 「成果物の扱い」）。確認で、書き込みの失敗が分かったときは、mayor との往復を終えて、最終確認へ進む（「返ってきた報告書の確認」の 6.）。
5. `at_cap` が false のとき：1. に戻る。`at_cap` が true のとき：mayor との往復を終える。4. を行ったうえで終えたときは、mayor が、直すことは無いと返さないまま、往復が終わったことになる。PM は、この回の MayorReview と、それへの report-writer の答え（4. で保存した `report_response_mayor_r{N}.json` の `revision_notes`）を、最終確認で課長に示す。

mayor の呼び出しの前後に、`task-start` と `task-end`（`--task "mayor_review"`）を打ってよい。打つかどうかは任意で、失敗しても先へ進む。

上の確認と、首長レビューの往復を終えたら、レポート作成の計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py end --phase "report" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

## 11. 最終確認（ゲート）

最終確認も、課長の承認を待つ場面なので、ゲートの計測で挟む。課長が報告書を読む時間を、ゲートの時間として記録するためである。課長に示す直前に、ゲートの計測を始める。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-open --gate "final" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

このゲートでは、課長の承認が要る。PM は、課長に「レポートを確認してください。問題なければ最終承認をお願いします。」と伝える。あわせて、mayor の最後の総括（MayorReview の `overall_note`）を示す。そのうえで、いまのデータで続けて調べられることを示し、分析をもう一度行うかどうかを、課長に尋ねる（下の「続けて調べられることの示し方」）。mayor が、直すことは無いと返さないまま、首長レビューの往復が終わったときは、mayor の最後の意見と、それへの report-writer の答え（首長レビューの 4. で保存したもの）も示す。

課長が答えたら、次のことをする前に、ゲートの計測を終える。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py gate-close --gate "final" --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

課長が、報告書を直すよう求めたときは、レポート作成の計測を始め直し（`phase_timer.py start --phase "report"`）、次のように進める。PM は、Agent で report-writer を呼び、修正を依頼する。最初に渡した ReportSpec に、課長の求めを、言い換えずに添えて渡す（`kacho_request`）。返ってきたら、「返ってきた報告書の確認」を、もう一度行う。直した報告書を mayor にもう一度読んでもらうかどうかは、PM が、課長の求めの中身から判断する。報告書の結論や、政策への示唆が変わる、大きな直しのときは、首長レビューの往復を、続きから行う。回数の記録は、初期化し直さない。回数がすでに上限に達しているときは、mayor は 1 回だけ報告書を読み、その回が最後の回になる。PM は、このあいだの依頼のすべて（作業の名前の警告による修正の依頼を除く）に、課長の求めを、言い換えずに添える。直しを終えたら、レポート作成の計測を終え（`phase_timer.py end --phase "report"`）、もう一度、最終確認を行う。

最終承認を受けたら、計測の集計を出力し、課長に示す。課長が、次のサイクルに進むと答えたときも、PM は、最終承認を受けたものとして扱う。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py report --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

続けて、PM は、最終承認を受けた報告書と、その図を、`$CASE_DIR/output` の直下に写す。課長が、報告書を、いつも同じ保存場所で開けるようにするためである。サイクルの作業フォルダにある元のファイルは、動かさない。

```bash
set -e
cp "$OUTPUT_DIR/report_draft.md" "$CASE_DIR/output/report_draft.md"
if [ -d "$OUTPUT_DIR/figures" ]; then mkdir -p "$CASE_DIR/output/figures"; cp -r "$OUTPUT_DIR/figures/." "$CASE_DIR/output/figures/"; fi
```

コマンドが 0 以外の終了番号で終わったときは、PM は、止まって、画面に出た説明を課長に示す。`output` の直下に、前のサイクルの報告書があるときは、新しい報告書に置き換わる。前のサイクルの報告書は、そのサイクルの作業フォルダに残る。

このあとの進め方は、課長の答えによって変わる。

- 課長が、次のサイクルに進むと答えたとき：報告書を `output` の直下に保存したことを、一言で伝えてから、「次のサイクル」へ進む。案件は、まだ締めくくらない。
- それ以外のとき（課長が、最終承認だけを答えたときを含む）：下の「案件の締めくくり」へ進む。PM は、次のサイクルに進むかどうかを、尋ね直さない。

### 続けて調べられることの示し方

PM は、このサイクルで受け取ったものをもとに、いまのデータで続けて調べられることを課長に示し、分析をもう一度行うことを提案する。課長が、次のサイクルに進むかどうかを決める材料にするためである。材料は、次の四つである。

- 計画書の仮説の一覧（`hypotheses`）のうち、計画に入れなかった問いや仮説。ただし、このデータでは確かめられないという理由で計画に入れなかったものは、除く。
- mayor が、首長チェックや首長レビューで求めたことのうち、このサイクルでは答えられなかったもの。
- econometrician が、結果検証で示した、次に調べること（`fix_type` が `upgrade_path` の指摘）のうち、いまのデータで調べられるもの。
- 探索的な分析として追加できる範囲を超えるために、analysis-designer が断った提案。

結果の確認で、課長が追加の分析を求めていたときは、その求めも加える。PM は、材料に無い分析を、自分で考えて足さない。

提案の文は、決まった文にしない。PM が、この案件の報告書と材料に合わせて、平易な言葉で書く。提案では、次の四つを伝える。

- この報告書でまだ分かっていないことと、続けて調べれば分かる見込みのあること。課長が、何を調べ直すのかが分かるように、この案件の中身に即して、具体的に書く。
- 課長が望めば、その点について、分析の計画から報告書までを、もう一度行うこと。
- もう一度行うときは、計画と結果を途中で知らせるが、課長の答えを待たずに、報告書まで進めること。
- もう一度行うかどうかと、ほかに調べたいことがあるかどうかの問い。

材料が一つも無いときは、続けて調べられることが見当たらないと伝える。このときも、課長が調べたいことを挙げれば、次のサイクルに進める。

次のサイクルで実際に何を調べるかは、analysis-designer が、次のサイクルの分析設計で決める。PM は、課長に、調べることの一つ一つについての承認を求めない。

### 案件の締めくくり

PM は、報告書を PDF と Word でも保存するかを、課長に尋ねる。スキル `report-export` を、案件名を引数にして使う（尋ね方、書き出し方、失敗したときの扱いは、スキルに従う）。スキルは、`$CASE_DIR/output` の直下にある報告書（最後に最終承認を受けた報告書）を書き出す。報告書の中身は変わらないので、承認のゲートとしては扱わず、ゲートの計測（`gate-open` と `gate-close`）もしない。

最後に、成果物の場所を一言添えて、案件を締めくくる。これが案件の最後の行動である。「案件フォルダの作成」で伝えた場所と同じ場所を、完了したときにもう一度伝える。

```
成果物は projects/260717_01/output に保存しました。
```

## 12. 次のサイクル

PM は、最終確認で、課長が、次のサイクルに進むと答えたときに、この節の手順を行う。次のサイクルでは、分析設計から最終確認までを、1 サイクル目と同じ手順で、もう一度行う。要件整理、要件の確認、先行研究と外部データの調査は、行わない。サイクルの数に、上限は無い。何サイクル目でも、この節の手順で進める。

### 作業フォルダの作成

PM は、次のコマンドで、次のサイクルの作業フォルダを作り、案件を通じて変わらないファイルを、1 サイクル目の作業フォルダから写す。`<CASE_DIR の実値>` は、「案件フォルダの作成」で覚えた実値に置き換える。

```bash
set -e
CASE_DIR="<CASE_DIR の実値>"
FIRST_DIR="$CASE_DIR/output/cycles/cycle_1"
N=2
while [ -e "$CASE_DIR/output/cycles/cycle_$N" ]; do N=$((N + 1)); done
OUTPUT_DIR="$CASE_DIR/output/cycles/cycle_$N"
mkdir -p "$OUTPUT_DIR"
cp "$FIRST_DIR/.config_snapshot.json" "$FIRST_DIR/requirements_summary.json" "$FIRST_DIR/data_audit.json" "$FIRST_DIR/data_summary.json" "$OUTPUT_DIR/"
if [ -f "$FIRST_DIR/research_candidates.json" ]; then cp "$FIRST_DIR/research_candidates.json" "$OUTPUT_DIR/"; fi
echo "$N"
echo "$OUTPUT_DIR"
```

PM は、このコマンドが出力した、サイクルの番号と、新しい `OUTPUT_DIR` の実値を覚えておく。このあとの手順の `$OUTPUT_DIR` は、新しい作業フォルダを指す。PM は、前のサイクルの作業フォルダにあるファイルを、書き換えない。

写すファイルは、上限の設定の写し、要件のまとめ、データ検査の結果、列ごとの集計値と、researcher が返した一覧（あるときだけ）である。上限の設定の写しも写す理由は、サイクルが変わっても、案件の途中で上限が変わらないようにするためである。`harness_config.py --write-snapshot` は、動かし直さない。

コマンドが 0 以外の終了番号で終わったときは、PM は、止まって、画面に出た説明を課長に示す。

続けて、PM は、このサイクルの計測の記録を、新しい作業フォルダに作る。

```bash
bash "$LAYER_DIR/tools/run" phase_timer.py reset --file "$OUTPUT_DIR/.phase_timing.jsonl"
```

### 1 サイクル目と違うところ

PM は、作業フォルダを作ったあと、「分析設計」から「最終確認」までを、1 サイクル目と同じ手順で進める。違うところは、次のとおりである。

- 列ごとの集計値は、作り直さない。写したものを使う。
- 初回の設計の依頼に、次の三つを足す（形は `agents_ICD/design_ICD.md` → 「初回設計の依頼」が定める）。一つ目は、前のサイクルの作業フォルダの絶対パスである（`previous_cycle_dirs`。古い順に、すべてのサイクルの分を書く）。二つ目は、最終確認で課長に示した、続けて調べられることである（`next_cycle_candidates`）。三つ目は、課長が挙げた、調べたいことである（`kacho_request`。言い換えずに書く。課長が挙げなかったときは、書かない）。
- analysis-designer への改訂の依頼と、結果検証の対応の依頼、mayor への首長チェックの依頼、econometrician への計画の審査の依頼にも、`previous_cycle_dirs` を足す。何回目の依頼でも、足す。どの役も、依頼のたびに新しく起動するので、いまが次のサイクルであることを、依頼からしか知ることができないためである。
- 手で置く外部データの予告は、行わない。analysis-designer は、次のサイクルの計画に、課長が新しく手で置く外部データを入れない。
- 計画の確認と、結果の確認では、課長の答えを待たずに進む（下の「計画の確認と結果の確認の進め方」）。
- 往復の回数と、探索的な分析の件数は、サイクルごとに数える。上限の値は、1 サイクル目と同じである。
- ReportSpec に、`cycle` と `previous_report_paths` を入れる。`key_message` は、報告書の全体から選ぶ。report-writer を呼ぶ前に、前のサイクルの報告書に載っている図を、このサイクルの作業フォルダに写す（「ReportSpec の組み立て」）。報告書は、1 サイクル目からこのサイクルまでの、すべての分析をもとに、新しく書いたものになる。

### 計画の確認と結果の確認の進め方

課長は、最終確認で、次のサイクルに進むと答えたときに、途中の答えを待たずに報告書まで進めることを、認めている。そのため、次のサイクルでは、PM は、計画の確認と結果の確認を、次のように進める。

1. PM は、1 サイクル目と同じ中身を、同じ形で、課長に示す。示すときに、答えを待たずに先へ進むことを、一言添える。課長に、承認するかどうかは尋ねない。
2. PM は、課長の答えを待たずに、課長が承認したときの手順で、先へ進む。ゲートの計測は、1 サイクル目と同じ位置で打つ（示す直前に `gate-open`、先へ進む前に `gate-close`）。

ただし、次の三つの場合は、PM は、1 サイクル目と同じに、課長に尋ねて、答えを待つ。

- 計画の確認で、取得できなかった外部データか、列を解決できなかった外部データがあるとき。課長が、進め方を選ぶ必要があるためである（「外部データの示し方」）。
- 課長が、途中で、調べることを変えるよう求めて、PM が、分析設計に戻ったとき（下の「課長が途中で求めを伝えたとき」）。戻ったあとの計画の確認で、答えを待つ。
- 計画が、課長が挙げた調べたいこと（`kacho_request`）と違うとき。課長が挙げたことが、計画に入っていないときと、課長が挙げたことの分析に使う変数が、分析に使えないと分かったときである。PM は、計画書と、前処理のあとの確かめの結果を、課長が挙げたことと照らす。違う所があるときは、計画の確認で、違う所と、その理由を、課長に示す。

PM は、課長の答えを待たずに進めた確認で示した中身を、最終確認で、報告書と一緒に、もう一度示す。課長が、途中で示した中身を、読んでいないことがあるためである。課長が、最終確認で、探索的なタスクの削除を指示したときは、PM は、「探索的なタスクの削除」の手順で消したあと、「最終確認」の、課長が報告書を直すよう求めたときの手順で、報告書を直す。

### 課長が途中で求めを伝えたとき

次のサイクルでは、PM は、計画と結果を課長に示したあと、答えを待たずに進む。そのため、課長が、途中で、PM に求めを伝えることがある。

課長が、調べることを変えるよう求めたときは、PM は、分析設計に戻って、計画を直し、そこから進め直す。計画の直し方は、「計画の承認の求め方」の、課長が計画を直すよう求めたときの手順と同じである。戻ったあとの計画の確認では、PM は、1 サイクル目と同じに、課長の承認を尋ね、答えを待つ。課長が求めた中身が計画に入ったことを、課長が確かめてから、先へ進むためである。計画の承認を受けたあとは、結果の確認を、待たずに進む。

課長が、やめるよう求めたときは、PM は、このサイクルをやめる（下の「サイクルを途中でやめるとき」）。

進めている工程をどうするか、戻る前に作ったファイルをどう扱うか、そのほかの求めにどう応えるかは、PM が判断する。

### サイクルを途中でやめるとき

次のサイクルは、次の場合に、最終承認の前に終わる。

- 課長が、やめるよう求めたとき。
- 計画の確認で、取得できなかった外部データか、列を解決できなかった外部データがあり、課長が、中断を選んだとき。
- PM が、止まって課長に示したあとで（道具が失敗したとき、重大な指摘が出たとき、など）、課長が、やめると答えたとき。

PM は、このサイクルの残りの手順を行わず、「案件の締めくくり」へ進む。作業フォルダと、計測の記録は、そのまま残す。`$CASE_DIR/output` の直下には、前のサイクルで最終承認を受けた報告書がある。PM は、このサイクルの分析を途中でやめたことと、成果物が、前のサイクルの報告書であることを、課長に伝える。

### 次のサイクルの分析の扱い

次のサイクルの計画に入れた分析は、探索的な分析として扱わない（`rules/statistical-integrity.md` → 「結果を見たあとにしてはいけないこと」）。結果が根拠となる範囲は、1 サイクル目と同じく、analysis-designer が計画書に書き、econometrician が計画の審査で確かめる。
