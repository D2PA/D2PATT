"""
summarize_data.py -- データの列ごとの集計値を、JSON のファイルに書き出す。

目的:
    表の CSV（一つ以上）の、表ごと・列ごとに、件数・欠損の数・値の種類の数と、
    数値の列の要約統計量、値の種類が少ない列の値ごとの件数を計算し、
    data_summary.json に書き出す。個人情報の列と自由記述の列は、どの表に
    あっても集計しない。どの列を集計しないかは、要件のまとめ
    （requirements_summary.json）の pii_columns と free_text_columns から決める。
    一覧の列は、どれかの表にあればよい。どの表にも無い列があれば止まる。

    列と列の関係（クロス集計、相関など）は計算しない。
    集計値もデータの値も、標準出力と標準エラーには出さない。

使い方:
    bash "$LAYER_DIR/tools/run" summarize_data.py \\
        --input <a.csv> [<b.csv> ...] \\
        --requirements <requirements_summary.json> \\
        --output <data_summary.json>

    --input には表の CSV を一つ以上渡す（シェルの *.csv でも渡せる）。表の名前は、
    ファイル名から拡張子を除いたもの。大文字と小文字を区別せずに重なれば止まる。

出力（data_summary.json。形は agents_ICD/design_ICD.md →「列ごとの集計値」）:
    {"value_counts_max_levels": 20,
     "tables": [{"table": <表の名前>, "n_rows": <行の数>, "columns": {...}}, ...]}
    表は、渡した順に並ぶ。

読める形式:
    .csv だけ -- utf-8-sig、cp932 の順に試す。どちらも、読めない文字があれば誤り
    Excel のファイル（.xlsx、.xls）は読まない。prepare_tables.py で表の CSV にしてから渡す

終了番号:
    0  書き出した。標準出力に、結果の概要の JSON を 1 行出す
    1  誤りで止まった（入力・要件のまとめ・列・書き込みの問題、Excel のファイル、
       表の名前の重なり、出力が入力のどれかと同じ、想定していない誤り）。
       出力は書いていない
    2  入力の CSV のどれかが UTF-8 でも Shift_JIS でも読めなかった。出力は書いていない
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

# value_counts を入れる、値の種類の数の上限（この数以下なら入れる）。設定にはしない。
VALUE_COUNTS_MAX_LEVELS = 20

# 数値の集計値を丸める有効数字の桁数。
SIGNIFICANT_DIGITS = 6

SUPPORTED_SUFFIXES = (".csv",)
EXCEL_SUFFIXES = (".xlsx", ".xls", ".xlsm")

# 試す順が大事：cp932 のバイト列は UTF-8 としてはほぼ必ず誤りになるので、UTF-8 を先に
# 試しても cp932 のファイルを読み違えない。逆の順だと、UTF-8 のファイルを文字化けした
# まま読み進めてしまう。profile_data.py と同じ順である。
BOUNDARY_ENCODINGS = ("utf-8-sig", "cp932")

# M3。profile_data.py の UNDECODABLE_MESSAGE と同じ文。道具は一つのファイルで
# 完結させるため、import せずにここに持つ。
UNDECODABLE_MESSAGE = (
    "入力ファイルの文字コードを判別できませんでした: {path}\n"
    "UTF-8 でも Shift_JIS でも読めませんでした。ファイルの文字コードを確認してください。"
)

MSG_INPUT_MISSING = "入力のファイル（{path}）がありません。"
MSG_INPUT_SUFFIX = "入力のファイル（{path}）の形式は、扱えません。扱えるのは、.csv です。"
MSG_INPUT_UNREADABLE = "入力のファイル（{path}）を読めません（{error}）。"
MSG_REQUIREMENTS_UNREADABLE = "要件のまとめ（{path}）を読めません（{error}）。"
MSG_REQUIREMENTS_SHAPE = "要件のまとめ（{path}）の pii_columns か free_text_columns の形が、様式と違います。"
MSG_COLUMNS_ABSENT = "要件のまとめに書かれた列が、データにありません：{names}。列ごとの集計値は、作っていません。"
MSG_OUTPUT_UNWRITABLE = "列ごとの集計値（{path}）を書き込めません（{error}）。"
MSG_UNEXPECTED = "想定していない誤りで止まりました（{error}）。列ごとの集計値は、作っていません。"
MSG_EXCEL = "Excel のファイル（{path}）は読めません。prepare_tables.py で表の CSV にしてから渡してください。"
MSG_DUPLICATE_TABLE = "表の名前が重なっています（{name}）。ファイル名を変えてから渡してください。"
MSG_SAME_PATH = "出力のファイル（{path}）が、入力のファイルか、要件のまとめと同じです。列ごとの集計値は、作っていません。"

# 見出しの数が本体の列の数より多く、列の対応を取れないときに M4 の {error} に入れる語。
HEADER_MISMATCH = "見出しの数が列の数と合いません"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_UNDECODABLE = 2

EPILOG = """\
終了番号:
  0  列ごとの集計値を書き出した。標準出力に概要の JSON を 1 行出す
  1  誤りで止まった。出力のファイルは書いていない（前からあるものも、そのまま）。
     出力のファイルが入力か要件のまとめと同じとき、想定していない誤りのときも 1
  2  入力の CSV のどれかが UTF-8 でも Shift_JIS でも読めなかった。出力のファイルは書いていない

止まったときにすること:
  標準エラーの「ERROR: 」で始まる文が、どのファイルの何がだめかを示す。
  - 入力のファイルが無い・形式が違う・読めない → ファイルの場所と形式（.csv）を確かめる
  - Excel のファイル → prepare_tables.py で表の CSV にしてから渡す
  - 表の名前が重なる → ファイル名を変えてから渡す
  - 文字コードを判別できない → ファイルを UTF-8 か Shift_JIS で保存し直す
  - 要件のまとめを読めない・形が違う → requirements_summary.json の様式を確かめる
  - 要件のまとめに書かれた列が、データに無い → 列の名前の書き違いを確かめる
  - 書き込めない → 出力先のフォルダがあるか、書き込めるかを確かめる
  - 出力のファイルが入力のどれかか要件のまとめと同じ → --output に別のファイルを指定する
  - 想定していない誤り → 同じ指定でもう一度動かし、続くなら、出た文をそのまま開発者に伝える
"""


class StopError(Exception):
    """誤りで止まるときに送出する。message は標準エラーに出す文、code は終了番号。"""

    def __init__(self, message: str, code: int = EXIT_ERROR) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


# ---------------------------------------------------------------------------
# 要件のまとめ
# ---------------------------------------------------------------------------

def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _is_free_text_entry(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and isinstance(value.get("column"), str)
        and isinstance(value.get("use_in_analysis"), bool)
    )


def load_requirements(path: Path) -> tuple[list[str], list[str]]:
    """要件のまとめから、個人情報の列と自由記述の列の名前を読む。

    free_text_columns は、use_in_analysis の値にかかわらず、すべての column を返す。

    Args:
        path: requirements_summary.json の絶対パス。

    Returns:
        (pii_columns, free_text の列の名前)。無い欄は空の配列として扱う。

    Raises:
        StopError: 読めない（M5）、または形が様式と違う（M6）。
    """
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise StopError(MSG_REQUIREMENTS_UNREADABLE.format(path=path, error=type(exc).__name__)) from None
    if not isinstance(content, dict):
        raise StopError(MSG_REQUIREMENTS_SHAPE.format(path=path))
    pii = content.get("pii_columns", [])
    free_text = content.get("free_text_columns", [])
    is_valid = _is_str_list(pii) and isinstance(free_text, list) and all(_is_free_text_entry(e) for e in free_text)
    if not is_valid:
        raise StopError(MSG_REQUIREMENTS_SHAPE.format(path=path))
    return list(pii), [entry["column"] for entry in free_text]


# ---------------------------------------------------------------------------
# 入力の読み込み
# ---------------------------------------------------------------------------

def _read_boundary_csv(path: Path, **options: Any) -> pd.DataFrame:
    """CSV を utf-8-sig、cp932 の順に読む。どちらも読めなければ M3 で止まる。

    options は pd.read_csv にそのまま渡す（見出しの行だけを読むときに使う）。
    """
    for encoding in BOUNDARY_ENCODINGS:
        try:
            return pd.read_csv(path, encoding=encoding, **options)
        except UnicodeDecodeError:
            continue
    raise StopError(UNDECODABLE_MESSAGE.format(path=path), EXIT_UNDECODABLE)


# 見出しの行だけを、pandas が名前を付け替える前の形で読むための指定。
_RAW_HEADER_OPTIONS: dict[str, Any] = {"header": None, "nrows": 1, "dtype": str, "keep_default_na": False}


def _header_cell(value: Any) -> str:
    """見出しのセルを文字列にする。空のセルは空文字にする。"""
    return "" if pd.isna(value) else str(value)


def _align_raw_headers(path: Path, df: pd.DataFrame, header_row: pd.DataFrame) -> list[str]:
    """付け替える前の見出しを、本体の列と同じ位置に並べる。

    見出しが本体の列より少ないときは、足りない位置を付け替えたあとの名前で埋める。
    多いときは、列の対応を取れないので M4 で止まる。
    """
    raw = [_header_cell(v) for v in header_row.iloc[0].tolist()] if len(header_row) else []
    if len(raw) > len(df.columns):
        raise StopError(MSG_INPUT_UNREADABLE.format(path=path, error=HEADER_MISMATCH))
    return raw + [str(c) for c in df.columns[len(raw):]]


def _read_frames(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """本体と、見出しの行（付け替える前の形）を読む。"""
    return _read_boundary_csv(path), _read_boundary_csv(path, **_RAW_HEADER_OPTIONS)


def check_input_path(path: Path) -> None:
    """入力のファイルを、読む前に確かめる。

    Raises:
        StopError: Excel のファイル、無い（M1）、形式が違う（M2）。
    """
    suffix = path.suffix.lower()
    if suffix in EXCEL_SUFFIXES:
        raise StopError(MSG_EXCEL.format(path=path))
    if not path.exists():
        raise StopError(MSG_INPUT_MISSING.format(path=path))
    if suffix not in SUPPORTED_SUFFIXES:
        raise StopError(MSG_INPUT_SUFFIX.format(path=path))


def check_table_names(paths: list[Path]) -> None:
    """表の名前（ファイル名から拡張子を除いたもの）が、大文字と小文字を区別せずに重ならないかを確かめる。"""
    seen: set[str] = set()
    for path in paths:
        key = path.stem.casefold()
        if key in seen:
            raise StopError(MSG_DUPLICATE_TABLE.format(name=path.stem))
        seen.add(key)


def read_input(path: Path) -> tuple[pd.DataFrame, list[str]]:
    """入力のファイルを、拡張子に応じて読む。

    Args:
        path: 入力のファイルの絶対パス。

    Returns:
        (読み込んだ DataFrame, 列ごとの付け替える前の見出し)。見出しは列と同じ位置に並ぶ。

    Raises:
        StopError: Excel のファイル、無い（M1）、形式が違う（M2）、文字コードを
            判別できない（M3）、ほかの理由で読めない（M4）。
    """
    check_input_path(path)
    try:
        df, header_row = _read_frames(path)
        return df, _align_raw_headers(path, df, header_row)
    except StopError:
        raise
    except Exception as exc:  # noqa: BLE001 -- 読めない理由は様々なので、クラス名だけを M4 で示す
        raise StopError(MSG_INPUT_UNREADABLE.format(path=path, error=type(exc).__name__)) from None


def check_columns_exist(
    frames: list[tuple[pd.DataFrame, list[str]]], pii: list[str], free_text: list[str]
) -> None:
    """要件のまとめに書かれた列が、どれかの表にあるかを確かめる（どの表にも無ければ M7）。

    付け替えたあとの列の名前か、付け替える前の見出しのどちらかにあれば、あるとみなす。
    """
    present: set[str] = set()
    for df, raw_headers in frames:
        present |= {str(c) for c in df.columns} | set(raw_headers)
    absent = list(dict.fromkeys(name for name in [*pii, *free_text] if name not in present))
    if absent:
        raise StopError(MSG_COLUMNS_ABSENT.format(names="、".join(absent)))


# ---------------------------------------------------------------------------
# 列ごとの集計
# ---------------------------------------------------------------------------

def _round_significant(value: float) -> float | None:
    """有効数字 6 桁に丸める。有限でない値（inf、nan）は None にする。"""
    if not math.isfinite(value):
        return None
    return float(f"{value:.{SIGNIFICANT_DIGITS}g}")


def is_numeric_column(series: pd.Series) -> bool:
    """数値の列か（真偽の列は除く）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def numeric_summary(present: pd.Series) -> dict[str, float | None]:
    """欠損を除いた数値の列から、七つの要約統計量を作る（四分位は pandas の既定の線形補間）。"""
    values = present.astype(float)
    std = values.std(ddof=1) if len(values) > 1 else None
    raw = {
        "mean": values.mean(),
        "std": std,
        "min": values.min(),
        "p25": values.quantile(0.25),
        "median": values.median(),
        "p75": values.quantile(0.75),
        "max": values.max(),
    }
    return {key: None if v is None else _round_significant(float(v)) for key, v in raw.items()}


def value_counts_summary(present: pd.Series) -> dict[str, int]:
    """値を文字列にしたものを名前に、件数を値にする。件数の多い順、同じなら名前の順。"""
    counts = Counter(str(v) for v in present.tolist())
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return dict(ordered)


def summarize_column(series: pd.Series) -> dict[str, Any]:
    """集計する列の集計値を、仕様の欄の順に作る。"""
    present = series.dropna()
    summary: dict[str, Any] = {
        "count": len(present),
        "missing": int(series.isna().sum()),
        "n_unique": int(present.nunique()),
    }
    if is_numeric_column(series) and summary["count"] >= 1:
        summary["numeric"] = numeric_summary(present)
    if summary["n_unique"] <= VALUE_COUNTS_MAX_LEVELS:
        summary["value_counts"] = value_counts_summary(present)
    return summary


def exclusion_reason(names: set[str], pii_set: set[str], free_text_set: set[str]) -> str | None:
    """列の名前の候補（付け替えたあとの名前と、付け替える前の見出し）から、外す理由を返す。

    個人情報が優先する。どちらにも当たらなければ None。
    """
    if names & pii_set:
        return "pii_column"
    if names & free_text_set:
        return "free_text_column"
    return None


def build_table_summary(
    table: str, df: pd.DataFrame, raw_headers: list[str], pii: list[str], free_text: list[str]
) -> dict[str, Any]:
    """一つの表の集計値（table、n_rows、columns）を、データの列の順に作る。

    列は、付け替えたあとの名前か、付け替える前の見出しのどちらかが pii_columns か
    free_text_columns にあれば集計しない。列と見出しの対応は位置で取る。
    """
    pii_set, free_text_set = set(pii), set(free_text)
    columns: dict[str, Any] = {}
    for position, column in enumerate(df.columns):
        name = str(column)
        reason = exclusion_reason({name, raw_headers[position]}, pii_set, free_text_set)
        if reason is not None:
            columns[name] = {"not_summarized": reason}
        else:
            columns[name] = summarize_column(df.iloc[:, position])
    return {"table": table, "n_rows": len(df), "columns": columns}


def build_summary(tables: list[dict[str, Any]]) -> dict[str, Any]:
    """data_summary.json の中身を作る。表は、渡した順に並ぶ。"""
    return {"value_counts_max_levels": VALUE_COUNTS_MAX_LEVELS, "tables": tables}


# ---------------------------------------------------------------------------
# 書き出し
# ---------------------------------------------------------------------------

def serialize_summary(summary: dict[str, Any]) -> bytes:
    """UTF-8、ensure_ascii=False、字下げ 2、改行は LF、最後に改行一つのバイト列にする。"""
    return (json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_atomically(path: Path, payload: bytes) -> None:
    """同じフォルダの一時ファイルに書いてから置き換える。途中で失敗しても前のファイルは壊さない。

    Raises:
        StopError: 書き込めない（M8）。
    """
    temp_name: str | None = None
    is_replaced = False
    try:
        with tempfile.NamedTemporaryFile("wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as handle:
            temp_name = handle.name
            handle.write(payload)
        os.replace(temp_name, path)
        is_replaced = True
    except OSError as exc:
        raise StopError(MSG_OUTPUT_UNWRITABLE.format(path=path, error=type(exc).__name__)) from None
    finally:
        if not is_replaced and temp_name is not None:
            _remove_quietly(temp_name)


def _remove_quietly(name: str) -> None:
    """一時ファイルを消す。消せなくても、もとの止まり方を優先して黙って進む。"""
    try:
        os.remove(name)
    except OSError:
        pass


def count_not_summarized(table: dict[str, Any]) -> int:
    """表の中で、集計しなかった列の数。"""
    return sum(1 for column in table["columns"].values() if "not_summarized" in column)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _reconfigure_streams() -> None:
    """標準出力と標準エラーを UTF-8 にする（cp932 の Windows で文字化けさせないため）。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "表の CSV（一つ以上）の、表ごと・列ごとの集計値を JSON に書き出す。"
            "個人情報の列と自由記述の列は、どの表にあっても集計しない。Excel は読まない"
            "（prepare_tables.py で表の CSV にしてから渡す）。"
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input",
        required=True,
        nargs="+",
        metavar="CSV",
        help="表の CSV。一つ以上（--input a.csv b.csv、または *.csv）。表は渡した順に並ぶ",
    )
    parser.add_argument("--requirements", required=True, metavar="FILE", help="要件のまとめ（requirements_summary.json）")
    parser.add_argument("--output", required=True, metavar="FILE", help="書き出す列ごとの集計値（data_summary.json）")
    return parser.parse_args(argv)


def _is_same_file(first: Path, second: Path) -> bool:
    """二つのパスが同じファイルを指すか。resolve() したパスで比べ、両方あれば samefile も使う。"""
    if first == second:
        return True
    try:
        return os.path.samefile(first, second)
    except OSError:
        return False


def check_output_distinct(input_paths: list[Path], requirements_path: Path, output_path: Path) -> None:
    """出力のファイルが、入力のどれかか要件のまとめと同じなら M10 で止まる。何も読み書きしない。"""
    if any(_is_same_file(output_path, other) for other in (*input_paths, requirements_path)):
        raise StopError(MSG_SAME_PATH.format(path=output_path))


def _table_report(table: dict[str, Any]) -> dict[str, Any]:
    """標準出力の概要に入れる、表ごとの数。"""
    n_not_summarized = count_not_summarized(table)
    n_columns = len(table["columns"])
    return {
        "table": table["table"],
        "n_rows": table["n_rows"],
        "n_columns": n_columns,
        "n_summarized": n_columns - n_not_summarized,
        "n_not_summarized": n_not_summarized,
    }


def run(input_paths: list[Path], requirements_path: Path, output_path: Path) -> dict[str, Any]:
    """集計して書き出し、標準出力に出す概要を返す。誤りは StopError で知らせる。"""
    check_output_distinct(input_paths, requirements_path, output_path)
    for path in input_paths:
        check_input_path(path)
    check_table_names(input_paths)
    pii, free_text = load_requirements(requirements_path)
    frames = [read_input(path) for path in input_paths]
    check_columns_exist(frames, pii, free_text)
    tables = [
        build_table_summary(path.stem, df, raw_headers, pii, free_text)
        for path, (df, raw_headers) in zip(input_paths, frames, strict=True)
    ]
    write_atomically(output_path, serialize_summary(build_summary(tables)))
    return {"output": str(output_path), "tables": [_table_report(t) for t in tables]}


def main(argv: list[str] | None = None) -> int:
    """summarize_data の入口。

    Returns:
        0 書き出した、1 誤りで止まった（想定していない誤りを含む）、
        2 入力の CSV の文字コードを判別できなかった。
    """
    _reconfigure_streams()
    args = _parse_args(argv)
    try:
        report = run([Path(p).resolve() for p in args.input], Path(args.requirements).resolve(), Path(args.output).resolve())
    except StopError as exc:
        print(f"ERROR: {exc.message}", file=sys.stderr)
        return exc.code
    except Exception as exc:  # noqa: BLE001 -- 説明の文に値が入りうるので、種類の名前だけを M9 で示す
        print(f"ERROR: {MSG_UNEXPECTED.format(error=type(exc).__name__)}", file=sys.stderr)
        return EXIT_ERROR
    print(json.dumps(report, ensure_ascii=False))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
