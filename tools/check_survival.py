"""
check_survival.py -- 計画書の変数が、分析の表で分析に使えるかを、分析の表ごとに確かめる。

前処理のあと、計画書の分析の表（analysis_tables）ごとに、その表を読むタスクの
変数（target_variables）が、分析に使える状態かを確かめる。使えるとは、分析の表に
その列があり（名前の完全一致）、欠損を除いた値の種類が 2 以上あることである。

変数の名前は、列の名前と文字列として完全に一致するときだけ、一致とみなす。
計画書の短い名前や仮の名前が「たぶんこの列のことだ」と決めるのは判断であり、
形式的な性質ではないので、ここでは機械にしない。その代わりに、「列はあるが値が
潰れている」と「名前の合う列が無い」を区別して出し、列名の解決（判断）は、
計画書を持つ側に任せる。

使い方:
    python tools/check_survival.py --tables-dir <分析の表のフォルダ（analysis_tables）>
                                   --brief <計画書（analysis_brief.json）>
                                   [--file <出力の JSON のパス>]

動き:
    計画書の analysis_tables の順に、分析の表ごとに <tables-dir>/<name>.csv を
    utf-8-sig で読む。その表を読むタスク（analysis_table がその名前のタスク）の
    target_variables を、タスクの順に、重なりを除いて並べ、変数ごとに、列が
    あるか（完全一致）と、欠損を除いた値の種類の数を調べる。同じ名前の変数でも、
    別の分析の表を読むタスクのものは、表ごとに確かめる。

    変数ごとの状態（三つ）:
        ok          -- 列があり、欠損を除いた値の種類が 2 以上（分析に使える）。
        degenerate  -- 列はあるが、欠損を除いた値の種類が 2 未満（一つの値だけ、
                       またはすべて欠損）。列が潰れていて、分析に使えない。
        not_found   -- 名前の合う列が、その分析の表に無い。別の名前で存在する
                       かもしれない。列名の解決の問題であり、潰れたのではない。

    全体の状態（三つ。すべての表の結果を合わせて決める）:
        all_usable        -- すべての変数が ok。
        needs_resolution  -- not_found があり、degenerate は無い。列名を解決すれば
                             使えるかもしれない、という合図であり、失敗ではない。
        has_degenerate    -- degenerate が一つ以上ある（not_found があってもこれ）。
                             列が本当に潰れているので、いちばん重い。

    「元の表」の列（もとにする表を縦につないだ分析の表にある列）があるときは、
    ok と degenerate の変数について、「元の表」の値ごとに、その変数の値がすべて
    欠けているかを調べ、すべて欠けている「元の表」の値（もとにする表の名前）を
    missing_in に並べる（無ければ空の配列）。「元の表」の列が無い表の変数には、
    missing_in を出さない。missing_in は、変数の状態にも、全体の状態にも、
    終了番号にも影響しない。「元の表」の列は文字として読む（「04」のような表の
    名前が、数の 4 にならないように）。missing_in には、表の名前を文字のまま並べる。

    標準出力に、1 行の JSON を出す:
        {"overall_status": <str>,
         "tables": [{"table": <str>, "n_rows": <int>,
                     "columns": [<列の名前>, ...]  # not_found がある表だけ
                    }, ...],
         "results": [{"table": <str>, "variable": <str>, "status": <str>,
                      "distinct_non_null_count": <int>,
                      "non_null_count": <int | null>,
                      "missing_in": [<元の表の値>, ...]  # 「元の表」がある表の ok と degenerate だけ
                     }, ...]}

    non_null_count は、列の欠損でないセルの数（計画の確認で、結合できた割合を
    見せるのに使う）。ok と degenerate では整数、not_found では null（数える列が
    無いため。distinct_non_null_count は、互換のため 0 のまま）。

個人情報の決まり（絶対）:
    出すのは、列の名前、「元の表」の値（表の名前）、数、状態だけである。
    セルの値も、値の種類そのものも、決して出さない。種類の「数」は出してよいが、
    種類の「値」は出してはならない。df.head() も、行の見本も、値の一覧も出さない。
    止まるときの文にも、例外の説明の文（値が入ることがある）は出さず、例外の
    クラスの名前だけを出す。

終了番号:
    0  all_usable        -- すべての変数が ok。
    1  has_degenerate    -- 潰れた列がある（本当の問題。課長に示し、黙って
                            捨てない）。
    2  使い方の誤り      -- 引数の誤り、計画書が無い・読めない、計画書に
                            analysis_tables か tasks が無い・形が違う、タスクが
                            計画書に無い分析の表を指している、分析の表の
                            フォルダやファイルが無い・読めない。
    3  needs_resolution  -- 見つからない変数があり、潰れた変数は無い。1 と分けて
                            あるので、呼び出し側は、潰れたと扱わずに列名の解決に
                            進める。失敗ではない。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Per-variable status constants
# ---------------------------------------------------------------------------

STATUS_OK = "ok"
STATUS_DEGENERATE = "degenerate"
STATUS_NOT_FOUND = "not_found"

# ---------------------------------------------------------------------------
# Overall status constants (no `all_survived` boolean -- same vocabulary layer)
# ---------------------------------------------------------------------------

OVERALL_ALL_USABLE = "all_usable"
OVERALL_NEEDS_RESOLUTION = "needs_resolution"
OVERALL_HAS_DEGENERATE = "has_degenerate"

# ---------------------------------------------------------------------------
# Exit codes -- four distinguishable states; needs_resolution (3) is kept
# separate from has_degenerate (1) on purpose.
# ---------------------------------------------------------------------------

EXIT_ALL_USABLE = 0
EXIT_HAS_DEGENERATE = 1
EXIT_USAGE = 2
EXIT_NEEDS_RESOLUTION = 3

_EXIT_BY_OVERALL = {
    OVERALL_ALL_USABLE: EXIT_ALL_USABLE,
    OVERALL_HAS_DEGENERATE: EXIT_HAS_DEGENERATE,
    OVERALL_NEEDS_RESOLUTION: EXIT_NEEDS_RESOLUTION,
}

# ---------------------------------------------------------------------------
# Self-explaining exit codes
#
# The caller of this tool is an agent that may otherwise read any non-zero exit
# as "the tool broke". Two of the three non-zero codes here are the opposite:
# they are results the run is supposed to produce. So the tool states, on
# stderr and in --help, what each code means and what the next move is. These
# strings are self-contained on purpose -- they name no document and no section,
# because a pointer into prose dies the moment the prose is reorganised.
# ---------------------------------------------------------------------------

#: Printed to stderr when the run ends in has_degenerate (exit 1).
_DEGENERATE_NOTE = (
    "has_degenerate (exit 1): a variable exists but has collapsed (fewer than 2 "
    "distinct non-null values). This is a finding, not a tool failure. Report "
    "the affected variables upward (listed in the JSON on stdout); do not drop, "
    "rename, or substitute variables to make the check pass."
)

#: Printed to stderr when the run ends in needs_resolution (exit 3).
#:
#: Deliberately does NOT tell its reader to resolve the names: whoever runs
#: this check is usually not the role that owns the brief, and resolving a
#: short or placeholder name to a real column is a judgement that belongs to
#: that owner. So the first action named here is "pass it up".
_NEEDS_RESOLUTION_NOTE = (
    "needs_resolution (exit 3): some variables were not found by exact column "
    "name and none are degenerate. This is NOT a failure. Pass the JSON on "
    "stdout upward unchanged. Resolving the brief's variable names to the "
    "actual column names belongs to whoever owns the brief, and this check is "
    "re-run once they are resolved -- do not resolve or substitute them here."
)

#: Shown as the --help epilog, so the code list travels with the tool and
#: cannot be looked for in a document that has since been reorganised.
_EXIT_HELP = """\
Exit codes:
  0  all_usable -- every approved variable exists and carries signal. Nothing
     to do.
  1  has_degenerate -- a variable exists but has collapsed (fewer than 2
     distinct non-null values). This is a finding, not a tool failure. Report
     the affected variables upward; do not drop, rename, or substitute
     variables to make the check pass.
  2  usage error -- bad arguments; a missing or unreadable brief; a brief
     without a well-formed analysis_tables or tasks; a task whose
     analysis_table is not in analysis_tables; or a missing or unreadable
     analysis table (<tables-dir>/<name>.csv). The message on stderr names the
     cause. Fix the invocation or the input and re-run.
  3  needs_resolution -- some variables were not found by exact column name and
     none are degenerate. This is NOT a failure. Pass the JSON upward
     unchanged. Resolving the brief's variable names to the actual column names
     belongs to whoever owns the brief, and this check is re-run once they are
     resolved -- do not resolve or substitute them here.
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _exit2(message: str) -> None:
    """Print message to stderr and exit with the usage-error code (2)."""
    print(message, file=sys.stderr)
    sys.exit(EXIT_USAGE)


def _classify(distinct_non_null_count: int, present: bool) -> str:
    """Map a (presence, distinct-non-null-count) pair to a per-variable status.

    The decision rule itself is unchanged from the original tool (column must
    exist AND have >= 2 distinct non-null values to be ``ok``); only the
    classification of the failure cases is refined so that "column exists but
    collapsed" (``degenerate``) is separated from "no matching column"
    (``not_found``).

    Args:
        distinct_non_null_count: Number of distinct non-null values in the
            column. Ignored when ``present`` is False.
        present: Whether the column exists in the CSV (exact-name match).

    Returns:
        One of ``"ok"``, ``"degenerate"``, ``"not_found"``.
    """
    if not present:
        return STATUS_NOT_FOUND
    if distinct_non_null_count < 2:
        # 0 distinct = entirely null; 1 distinct = single constant. Either way
        # the column exists but carries no analysable signal.
        return STATUS_DEGENERATE
    return STATUS_OK


def _overall_status(results: list[dict]) -> str:
    """Derive the overall status from the per-variable statuses.

    Precedence: any ``degenerate`` -> ``has_degenerate`` (most severe; a real
    collapse outranks a name-resolution question). Otherwise any ``not_found``
    -> ``needs_resolution``. Otherwise ``all_usable``.

    An empty variable list is vacuously ``all_usable``.

    Args:
        results: Per-variable result dicts (each carrying a ``status``).

    Returns:
        One of ``"all_usable"``, ``"needs_resolution"``, ``"has_degenerate"``.
    """
    statuses = {r["status"] for r in results}
    if STATUS_DEGENERATE in statuses:
        return OVERALL_HAS_DEGENERATE
    if STATUS_NOT_FOUND in statuses:
        return OVERALL_NEEDS_RESOLUTION
    return OVERALL_ALL_USABLE


# ---------------------------------------------------------------------------
# Core check
# ---------------------------------------------------------------------------

#: もとにする表を縦につないだ分析の表で、行がどの表から来たかを示す列の名前。
SOURCE_COLUMN = "元の表"


def _missing_in(df: pd.DataFrame, variable: str) -> list[str]:
    """「元の表」の値のうち、variable の値がすべて欠けているものを、現れた順に返す。

    返すのは「元の表」の値（もとにする表の名前）だけで、variable の値は返さない。
    「元の表」が欠損の行は、どの値にも数えない。
    """
    sources = df[SOURCE_COLUMN]
    present = df[variable].notna()
    missing: list[str] = []
    for source in pd.unique(sources.dropna()):
        if not present[sources == source].any():
            missing.append(str(source))
    return missing


def check_table(df: pd.DataFrame, table: str, variables: list[str]) -> list[dict]:
    """一つの分析の表で、変数ごとの状態を調べる。

    Args:
        df: 分析の表。
        table: 分析の表の名前。
        variables: 確かめる変数（重なりを除いたもの）。

    Returns:
        変数ごとの結果の一覧。列の名前、「元の表」の値、数、状態だけを含み、
        セルの値は含まない。
    """
    has_source = SOURCE_COLUMN in df.columns
    results: list[dict] = []
    for variable in variables:
        present = variable in df.columns
        if present:
            # nunique(dropna=True) は、欠損を除いた値の種類の数だけを数える。
            distinct_non_null_count = int(df[variable].nunique(dropna=True))
            non_null_count: int | None = int(df[variable].notna().sum())
        else:
            distinct_non_null_count = 0
            non_null_count = None
        result = {
            "table": table,
            "variable": variable,
            "status": _classify(distinct_non_null_count, present),
            "distinct_non_null_count": distinct_non_null_count,
            "non_null_count": non_null_count,
        }
        if present and has_source:
            result["missing_in"] = _missing_in(df, variable)
        results.append(result)
    return results


def check_survival(frames: list[tuple[str, pd.DataFrame, list[str]]]) -> dict:
    """分析の表ごとに、その表を読むタスクの変数が使えるかを確かめる。

    Args:
        frames: (分析の表の名前, 分析の表, 確かめる変数) の一覧。計画書の
            analysis_tables の順に並べる。

    Returns:
        ``{"overall_status": str, "tables": [...], "results": [...]}``。
        tables の columns は、not_found がある表でだけ出す。
    """
    tables: list[dict] = []
    results: list[dict] = []
    for table, df, variables in frames:
        table_results = check_table(df, table, variables)
        entry: dict = {"table": table, "n_rows": len(df)}
        if any(r["status"] == STATUS_NOT_FOUND for r in table_results):
            entry["columns"] = [str(c) for c in df.columns]
        tables.append(entry)
        results.extend(table_results)
    return {"overall_status": _overall_status(results), "tables": tables, "results": results}


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------


def _load_brief(brief_path: Path) -> dict:
    """計画書を読む。無い・読めない・オブジェクトでないときは 2 で止まる。"""
    if not brief_path.is_file():
        _exit2(f"計画書（{brief_path}）がありません。")
    try:
        with open(brief_path, encoding="utf-8") as fh:
            brief = json.load(fh)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        _exit2(f"計画書（{brief_path}）を JSON として読めません（{type(exc).__name__}）。")
    if not isinstance(brief, dict):
        _exit2(f"計画書（{brief_path}）の中身が、オブジェクトではありません。")
    return brief


def _table_names(brief: dict, brief_path: Path) -> list[str]:
    """計画書の analysis_tables から、分析の表の名前を、計画書の順に取り出す。"""
    tables = brief.get("analysis_tables")
    if tables is None:
        _exit2(f"計画書（{brief_path}）に、analysis_tables がありません。")
    is_valid = (
        isinstance(tables, list)
        and len(tables) > 0
        and all(isinstance(t, dict) and isinstance(t.get("name"), str) and t["name"] for t in tables)
    )
    if not is_valid:
        _exit2(
            f"計画書（{brief_path}）の analysis_tables の形が違います。"
            "name（文字列）を持つオブジェクトの、空でない配列にしてください。"
        )
    return list(dict.fromkeys(t["name"] for t in tables))


def _variables_by_table(brief: dict, brief_path: Path, names: list[str]) -> dict[str, list[str]]:
    """表ごとに、その表を読むタスクの target_variables を、タスクの順に、重なりを除いて並べる。"""
    tasks = brief.get("tasks")
    if tasks is None:
        _exit2(f"計画書（{brief_path}）に、tasks がありません。")
    if not isinstance(tasks, list):
        _exit2(f"計画書（{brief_path}）の tasks の形が違います。配列にしてください。")
    by_table: dict[str, dict[str, None]] = {name: {} for name in names}
    for index, task in enumerate(tasks):
        is_valid = (
            isinstance(task, dict)
            and isinstance(task.get("analysis_table"), str)
            and isinstance(task.get("target_variables"), list)
            and all(isinstance(v, str) for v in task["target_variables"])
        )
        if not is_valid:
            _exit2(
                f"計画書（{brief_path}）の tasks[{index}] の形が違います。"
                "analysis_table（文字列）と target_variables（文字列の配列）が要ります。"
            )
        table = task["analysis_table"]
        if table not in by_table:
            _exit2(
                f"計画書（{brief_path}）のタスク '{task.get('name')}' が読む分析の表 '{table}' は、"
                "analysis_tables にありません。"
            )
        for variable in task["target_variables"]:
            by_table[table][variable] = None
    return {name: list(variables) for name, variables in by_table.items()}


def _load_table(tables_dir: Path, name: str) -> pd.DataFrame:
    """分析の表 <tables_dir>/<name>.csv を読む。無い・読めないときは 2 で止まる。"""
    path = tables_dir / f"{name}.csv"
    if not path.is_file():
        _exit2(f"分析の表 '{name}' のファイル（{path}）がありません。")
    try:
        # utf-8-sig は BOM を許す。mask_pii.py の書き方に合わせている。
        # 「元の表」は表の名前なので、文字として読む（「04」を数の 4 にしない）。
        # dtype に挙げた列が表に無くても、pandas はそのまま読む。
        return pd.read_csv(path, encoding="utf-8-sig", dtype={SOURCE_COLUMN: str})
    except Exception as exc:  # noqa: BLE001 -- 読めない理由は様々。説明の文は値を含みうるので、クラス名だけを出す
        _exit2(f"分析の表 '{name}' のファイル（{path}）を CSV として読めません（{type(exc).__name__}）。")


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="check_survival.py",
        description=(
            "計画書の分析の表（analysis_tables）ごとに、その表を読むタスクの変数"
            "（target_variables）が、分析の表（<tables-dir>/<name>.csv）で分析に使えるか"
            "（列があり、欠損を除いた値の種類が 2 以上か）を確かめる。名前は完全一致で"
            "照らし、「列が潰れている」（degenerate）と「名前の合う列が無い」（not_found）を"
            "分けて出す。\n\n"
            "出すのは、列の名前、「元の表」の値（表の名前）、状態、数だけで、セルの値は出さない。"
        ),
        epilog=_EXIT_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--tables-dir",
        required=True,
        metavar="DIR",
        help="分析の表のフォルダ（analysis_tables）。分析の表ごとに <name>.csv を読む。",
    )
    parser.add_argument(
        "--brief",
        required=True,
        metavar="JSON",
        help="計画書（analysis_brief.json）のパス。analysis_tables と tasks を読む。",
    )
    parser.add_argument(
        "--file",
        metavar="OUT",
        default=None,
        help="結果の JSON を、標準出力に加えて書き出すファイルのパス（UTF-8）。",
    )
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def _force_utf8_streams() -> None:
    """標準出力・標準エラーを UTF-8 にする（日本語の列名と文を化けさせないため）。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            # 切り替えられない流れ（テストで包んだ流れなど）はそのまま使う。
            pass


def main(argv: list[str] | None = None) -> int:
    """check_survival の入口。

    Returns:
        all_usable なら 0、has_degenerate なら 1、needs_resolution なら 3、
        使い方・入出力・読み込みの誤りなら 2。
    """
    _force_utf8_streams()
    args = _parse_args(argv)

    brief_path = Path(args.brief)
    tables_dir = Path(args.tables_dir)
    brief = _load_brief(brief_path)
    names = _table_names(brief, brief_path)
    variables = _variables_by_table(brief, brief_path, names)
    if not tables_dir.is_dir():
        _exit2(f"分析の表のフォルダ（{tables_dir}）がありません。")
    frames = [(name, _load_table(tables_dir, name), variables[name]) for name in names]

    report = check_survival(frames)

    # 一度だけ JSON にし、標準出力とファイルの両方に使う。
    payload = json.dumps(report, ensure_ascii=False)

    if args.file is not None:
        out_path = Path(args.file)
        try:
            out_path.write_text(payload, encoding="utf-8")
        except OSError as exc:
            _exit2(f"結果を '{out_path}' に書き込めません（{type(exc).__name__}）。")

    print(payload)

    # The stderr notes below point at this JSON. stdout is block-buffered when
    # it is a pipe while stderr is not, so without this flush a caller merging
    # the two streams sees the note printed above the JSON it refers to.
    sys.stdout.flush()

    exit_code = _EXIT_BY_OVERALL[report["overall_status"]]
    if exit_code == EXIT_HAS_DEGENERATE:
        print(_DEGENERATE_NOTE, file=sys.stderr)
    elif exit_code == EXIT_NEEDS_RESOLUTION:
        print(_NEEDS_RESOLUTION_NOTE, file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
