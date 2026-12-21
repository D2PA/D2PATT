# 先行研究と外部データの調査での受け渡しの書式

この文書は、先行研究と外部データの調査で、PM と researcher の間でやり取りする依頼と返答の形を定める。この文書を読むのは、PM である。調査を行う条件（先行研究を調べるかどうかは PM が決めること、外部データの候補は `external_data_requested` が true の案件でだけ探すこと、何も見つからなくても分析は先へ進むこと）と手順は `playbooks/flow.md` と `playbooks/external_data.md` が、書類の形は `schemas/research-output.json` が定める。

## 1. 調査の依頼（PM から researcher へ）

タイミング：要件の確認で承認されたあと、分析設計の前。

```json
{
  "requirements_path": "<OUTPUT_DIR/requirements_summary.json の絶対パス>",
  "data_audit_path": "<OUTPUT_DIR/data_audit.json の絶対パス>",
  "schema_path": "<LAYER_DIR/agents_ICD/schemas/research-output.json の絶対パス>",
  "prior_research_requested": true
}
```

`prior_research_requested` には、PM が先行研究を調べると決めたかどうかを、true か false で書く（決め方は、`playbooks/flow.md` → 「先行研究と外部データの調査」が定める）。外部データの候補を探すかどうかは、依頼に書かない。researcher が、要件のまとめの `external_data_requested` から読む。

researcher は、三つのファイルを Read で読む。三つとも場所を渡すのは、次の二つの理由による。researcher が Read で開けるファイルは、この三つに限られている（`rules/security.md` → 「役と道具の分離」）。また、researcher は Bash を持たないので、絶対パスを自分で組み立てられない。

## 2. 調査の結果（researcher から PM へ）

researcher は、ResearchOutput（形は `schemas/research-output.json` が定める）を返す。項目は、次の三つである。

- `candidates`：結合したり、参照値として比べたりするのに使える、外部データの候補。一つの候補に書く 8 つの項目は、様式が定める。`external_data_requested` が false の案件では、空になる。
- `prior_findings`：データではない、これまでに分かっていること（先行研究の知見）。一件ごとに、知見の内容、出典の名前、URL の三つを書く。URL の無い知見は、様式の検証で誤りになるので、載せられない。依頼の `prior_research_requested` が false のときは、空になる。
- `note`：候補が一つも無いときの理由や、analysis-designer に伝えたいこと。

適切な候補が無いときは、`candidates` を空にし、`note` に理由を書く。

## 3. 調査の結果を受け取ったあと

PM は、ResearchOutput を `<OUTPUT_DIR>/research_candidates.json` に保存する。このファイルに記録するのは、提案と、取得の手順と URL だけである。外部データそのものは置かない。

保存したら、PM は、様式どおりかを確かめる。確かめ方と、様式どおりでなかったときの扱いは、`playbooks/external_data.md` → 「researcher への調査の依頼」が定める。様式どおりだったときだけ、PM は、分析設計で、このファイルの場所を analysis-designer への依頼に付ける（`agents_ICD/design_ICD.md` → 「初回設計の依頼」）。どの候補を使うかは、analysis-designer が選ぶ。選んだあとの取得と結合は、`playbooks/external_data.md` が定める。
