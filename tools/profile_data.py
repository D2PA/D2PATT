"""
profile_data.py -- 表の CSV の「構造」を、データ検査の結果（DataAuditResult）の JSON で出す。

目的:
    懸念の宣言が無い（security_concern=false）枝で、PM がデータ検査の結果を
    得るために使う。出すのは、表ごとの構造（行と列の数、列の名前、列ごとの
    欠損の数、重複した行の数）だけである。どれも決まった計算で正確に出せる。
    セルの値は一つも出さない。外部データの CSV の構造を見るのにも使う
    （playbooks/external_data.md → 「外部ファイルの構造把握」）。

使い方:
    python tools/profile_data.py --input <a.csv> [<b.csv> ...]

    --input には CSV のファイルを一つ以上渡す（シェルの *.csv でも渡せる）。

読める形式:
    .csv だけ。文字コードは utf-8-sig、読めなければ cp932 の順に試す
    （errors は指定しない。どちらでも読めなければ止まる）。
    Excel のファイル（.xlsx、.xls）は読まない。prepare_tables.py で表の CSV に
    してから渡す。

出力:
    標準出力に、1 行の JSON を出す。形は、表の数にかかわらず
    agents_ICD/schemas/analysis-output.json#/$defs/DataAuditResult、つまり
        {"tables": [ <TableAuditResult>, ... ]}
    である。表ごとの形は $defs/TableAuditResult
        table, n_rows, n_cols, columns, missing_counts, duplicate_rows, quality_issues
    で、table はファイル名から拡張子を除いたもの、並びは渡した順である。
    quality_issues はいつも []（個人情報の検出は、懸念のある枝の data-audit の役目）。
    source_encoding は出さない。

    使うのは df.shape / df.columns / df.isna().sum() / df.duplicated().sum() だけ。
    df.head() などの行の印字はせず、セルの値は一つも出さない。宣言にかかわらず
    行の値を出さないのは docs/design.md 2-6 の設計上の決めごとであり、ここで
    緩めてはならない。

    渡したファイルのうち一つでも読めないときは、何も出力せずに止まる。

終了番号:
    0  すべての表の構造を出した
    1  止まった（ファイルが無い・読めない、.csv 以外の拡張子、Excel のファイル、
       表の名前が大文字と小文字を区別せずに重なる）。標準エラーの文に従って直す
    2  どれかの CSV が、UTF-8 でも Shift_JIS（cp932）でも読めなかった
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

_EXIT_HELP = """\
終了番号:
  0  すべての表の構造を、{"tables": [...]} の形で標準出力に出した。
  1  止まった。標準出力には何も出さない。原因は標準エラーに「ERROR: 」で示す。
     - ファイルが無い・読めない、.csv 以外の拡張子 → パスと形式を確かめる
     - Excel のファイル → prepare_tables.py で表の CSV にしてから渡す
     - 表の名前（ファイル名から拡張子を除いたもの）が、大文字と小文字を区別せずに
       重なる → ファイル名を変えてから渡す
  2  どれかの CSV が、UTF-8 でも Shift_JIS（cp932）でも読めなかった。
     そのファイルを UTF-8 か Shift_JIS で保存し直してから渡す。
"""


def profile_dataframe(df: pd.DataFrame, table: str) -> dict:
    """df の構造を、TableAuditResult の形の dict で返す。

    構造の集計値だけを読み、セルの値は読まない。

    Args:
        df: 入力の DataFrame。
        table: 表の名前。

    Returns:
        table、n_rows、n_cols、columns、missing_counts、duplicate_rows、
        quality_issues（いつも []）を持つ dict。
    """
    n_rows, n_cols = df.shape
    columns = [str(c) for c in df.columns.tolist()]
    # isna().sum() は列ごとの欠損の数。値ではなく数である。
    missing_counts = {str(col): int(count) for col, count in df.isna().sum().items()}
    duplicate_rows = int(df.duplicated().sum())
    return {
        "table": table,
        "n_rows": int(n_rows),
        "n_cols": int(n_cols),
        "columns": columns,
        "missing_counts": missing_counts,
        "duplicate_rows": duplicate_rows,
        "quality_issues": [],
    }


# 境界で試す文字コードの順。この順に意味がある。cp932 のバイト列はまず UTF-8 として
# 不正なので、UTF-8 を先に試しても cp932 のファイルを読み違えない。逆の順では、
# UTF-8 のファイルを cp932 で文字化けしたまま読めてしまう。
BOUNDARY_ENCODINGS = ("utf-8-sig", "cp932")

UNDECODABLE_MESSAGE = (
    "入力ファイルの文字コードを判別できませんでした: {path}\n"
    "UTF-8 でも Shift_JIS でも読めませんでした。ファイルの文字コードを確認してください。"
)

EXCEL_MESSAGE = (
    "Excel のファイル（{path}）は読めません。"
    "prepare_tables.py で表の CSV にしてから渡してください。"
)

DUPLICATE_NAME_MESSAGE = "表の名前が重なっています（{name}）。ファイル名を変えてから渡してください。"

_EXCEL_SUFFIXES = (".xlsx", ".xls", ".xlsm")


class UndecodableInputError(Exception):
    """境界の CSV が、utf-8-sig でも cp932 でも読めなかった。"""


def _read_boundary_csv(input_path: Path) -> pd.DataFrame:
    """利用者が渡した CSV を読む。

    どちらの試みも errors を指定しない。読めないファイルは、値を化けさせて
    通すのではなく、はっきり止める。

    NOTE: mask_pii.py にも同じ形の関数がある。道具は一つのファイルで完結させる
    ので、共通のモジュールにせず、重ねて持つ。
    """
    for encoding in BOUNDARY_ENCODINGS:
        try:
            return pd.read_csv(input_path, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise UndecodableInputError(UNDECODABLE_MESSAGE.format(path=input_path))


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="profile_data.py",
        description=(
            "表の CSV（一つ以上）の構造を、データ検査の結果（DataAuditResult、"
            '{"tables": [...]}）の JSON で標準出力に出す。構造だけを出し、'
            "行の値は一つも出さない。Excel は読まない（prepare_tables.py で表の CSV にする）。"
        ),
        epilog=_EXIT_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input",
        required=True,
        nargs="+",
        metavar="CSV",
        help="表の CSV のパス。一つ以上（--input a.csv b.csv、または *.csv）。出力は渡した順に並ぶ。",
    )
    return parser.parse_args(argv)


def _force_utf8_streams() -> None:
    """標準出力・標準エラーを UTF-8 にする。

    cp932 の Windows でも、日本語の列名と日本語の文が化けないようにするため。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            # 切り替えられない流れ（テストで包んだ流れなど）はそのまま使う。
            pass


def _error(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    """profile_data の入口。

    Returns:
        0＝出した／1＝止まった／2＝文字コードを判別できない CSV があった。
    """
    _force_utf8_streams()
    args = _parse_args(argv)
    paths = [Path(p).resolve() for p in args.input]

    # --- 読む前に、すべての入力を確かめる -----------------------------------
    for path in paths:
        suffix = path.suffix.lower()
        if suffix in _EXCEL_SUFFIXES:
            _error(EXCEL_MESSAGE.format(path=path))
            return 1
        if suffix != ".csv":
            _error(f"読めるのは .csv だけです（{path} の拡張子は '{suffix}'）。")
            return 1
        if not path.is_file():
            _error(f"入力のファイルが見つかりません: {path}")
            return 1

    seen: dict[str, str] = {}
    for path in paths:
        name = path.stem
        key = name.casefold()
        if key in seen:
            _error(DUPLICATE_NAME_MESSAGE.format(name=name))
            return 1
        seen[key] = name

    # --- 読む（一つでも読めなければ、何も出さない） --------------------------
    tables: list[dict] = []
    for path in paths:
        try:
            df = _read_boundary_csv(path)
        except UndecodableInputError as exc:
            _error(str(exc))
            return 2
        except Exception as exc:  # noqa: BLE001 -- 例外の説明の文は値を含みうるので、クラス名だけを出す
            _error(f"入力のファイル（{path}）を CSV として読めませんでした（{type(exc).__name__}）。")
            return 1
        tables.append(profile_dataframe(df, path.stem))

    # 構造の JSON だけを、標準出力に出す。
    print(json.dumps({"tables": tables}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
