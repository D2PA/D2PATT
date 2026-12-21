"""
prepare_tables.py -- 課長が置いたファイルを、表ごとの CSV（表の CSV）と、表の一覧（tables.json）にそろえる。

目的:
    案件の入口で、PM が、懸念の宣言にかかわらず動かす（playbooks/flow.md →
    「表をそろえる」）。--input-dir の直下のファイルを読み、CSV・TSV は一つの表に、
    Excel（.xlsx、.xlsm）はシートごとに一つの表にして、--output-dir に
    「<表の名前>.csv」（BOM のある UTF-8）と、表の一覧 tables.json を書く。
    表の上の題や注の行、表の下の注や出典の行、値の無い行と列を除き、見出しの行を
    決め、結合したセルに値を入れ、列の名前をそろえる。道具が決めたことと、
    確かめてほしいことは、表ごとに、決まった文で tables.json の checks に書く。

使い方:
    bash "$LAYER_DIR/tools/run" prepare_tables.py \\
        --input-dir "$CASE_DIR/input" \\
        --output-dir "$CASE_DIR/input/tables" \\
        [--header-row "<表の名前>=<行>" ...]

    --header-row は、見出しの行を指定するときだけ書く。表ごとに一つ書き、何度でも
    書ける。見出しが 2 行以上のときは "<表の名前>=<始めの行>-<終わりの行>"。行は、
    元のファイルでの行の番号（1 から数える）。表の名前と行は、最後の「=」で分ける。

読むもの:
    --input-dir の直下のファイルだけ。サブフォルダの中は読まない（サブフォルダは
    skipped に書く）。--output-dir 自身、名前が「.」か「~$」で始まるもの、
    Thumbs.db と desktop.ini は、読まず、一覧にも書かない。
    - .csv / .tsv  : 文字コードは utf-8-sig、読めなければ cp932（errors は指定しない）。
                     区切りは、.tsv はタブ、.csv は先頭の 20 行でタブがカンマより
                     多ければタブ、そうでなければカンマ。値は、読んだ文字のまま写す。
    - .xlsx / .xlsm: openpyxl で、保存されている計算の結果を読む（data_only=True）。
                     非表示のシートも表にする。
    - そのほか     : 表にせず、skipped に理由を書く（.xls もここ）。

書き出し:
    表の CSV と tables.json は、まず --output-dir と同じ親フォルダの中の一時フォルダに
    書き、すべて書けたら --output-dir と置き換える。前に作った表の CSV は残らない。
    次のときは、何も書かず、何も消さずに止まる（確かめは、書く前と、前のフォルダを
    退避する直前の二度行う。出力のフォルダの中のファイルは、名前だけを見て、中身は
    読まない）。
    - --output-dir が --input-dir と同じか、--input-dir を含む
    - --output-dir がファイルである
    - --output-dir がシンボリックリンクかジャンクションである（リンクは解かない。
      パスは、親のフォルダだけを解いた、リンクそのものの絶対パスで示す）
    - --output-dir がすでにあり、tables.json が無い、または読めないか形が違う
      （一番外がオブジェクトでない、tables の配列が無い、csv の欄が文字でない、など）
    - --output-dir の直下に、tables.json と、その tables の csv に挙がったファイルの
      ほかに、ファイルかフォルダがある（課長や PM が置いたものを消さないため）
    前のフォルダを消すときも、消すのは、退避したフォルダの中の tables.json と、
    そこに挙がった表の CSV だけである。置き換えにも、元に戻すことにも失敗したときは、
    前の表の CSV と表の一覧を、退避フォルダに残して止まる（そのパスを示す）。

出力:
    標準出力に、tables.json と同じ中身を 1 行の JSON で出す。セルの値と列の名前は、
    標準出力にも、標準エラーにも、tables.json にも出さない（表の CSV にだけ書く）。
    例外は、クラスの名前だけを出す（説明の文には値が入ることがあるため）。
    --header-row で指定したときは、checks に、始めの行だけの指定なら「見出しの始まりを、
    指定のとおり N 行目にしました。」を、範囲の指定なら「見出しを、指定のとおり N〜E 行目
    にしました。」（N と E が同じなら「N 行目」）を書く。

Excel の範囲:
    シートの範囲は、値の入ったセルだけから決める。書式だけのセルが遠くの行や列に
    あっても、そこまでは読まない。

終了番号:
    0  表を一つ以上書いた（skipped があっても 0）
    1  止まった。理由は標準エラーに「ERROR: 」で示す。--output-dir は変えていない
       （ただし、置き換えにも元に戻すことにも失敗したときは、前のものを退避フォルダに
       残したことと、そのパスを示す）
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

EXIT_OK = 0
EXIT_STOPPED = 1

#: CSV の文字コードを試す順。cp932 のバイト列は UTF-8 としてほぼ必ず誤りになるので、
#: UTF-8 を先に試しても cp932 のファイルを読み違えない（逆の順は、文字化けのまま通る）。
BOUNDARY_ENCODINGS = ("utf-8-sig", "cp932")

LISTING_NAME = "tables.json"
# ジャンクションの再解析点の印。stat のこの名前は Windows でだけ定まるので、ほかでは値を使う。
IO_REPARSE_TAG_MOUNT_POINT = getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003)
CSV_SUFFIXES = (".csv", ".tsv")
EXCEL_SUFFIXES = (".xlsx", ".xlsm")
IGNORED_NAMES = frozenset({"thumbs.db", "desktop.ini"})
IGNORED_PREFIXES = (".", "~$")

#: 見出しを探す行の数（値のある行で数える）と、区切りの文字を数える行の数。
HEADER_SEARCH_ROWS = 20
DELIMITER_SNIFF_LINES = 20
#: 見出しの行の数の上限（自動で決めるとき）。
MAX_HEADER_ROWS = 3
#: 表の名前の字数の上限。
MAX_NAME_LENGTH = 60
FALLBACK_NAME = "表"

#: Windows のファイル名に使えない文字（制御文字は別に扱う）。
_UNUSABLE_CHARS = frozenset('\\/:*?"<>|')
#: 表の下の注や出典の行の始まり（前に「（」か「(」があってもよい）。
_FOOTER_PATTERN = re.compile(r"^[（(]?(注|※|＊|\*|資料|出典|備考|参考)")
#: --header-row の行の指定。
_ROWS_PATTERN = re.compile(r"^([0-9]+)(?:-([0-9]+))?$")

# skipped の理由。
REASON_SUBFOLDER = "フォルダの中のファイルは読みません。読むときは、ファイルをフォルダから出して置き直してください。"
REASON_XLS = "古い形式の Excel のファイル（.xls）は読めません。Excel で開き、.xlsx の形式で保存し直してください。"
REASON_OTHER = "表として読める形式ではありません。読めるのは、.csv、.tsv、.xlsx、.xlsm です。"
REASON_EMPTY_SHEET = "値の無いシートです。"
REASON_EMPTY_CSV = "値の無いファイルです。"
REASON_UNDECODABLE = "文字コードを判別できません。UTF-8 か Shift_JIS で保存し直してください。"
REASON_CSV_UNREADABLE = "CSV として読めません（{error}）。"
REASON_EXCEL_UNREADABLE = (
    "Excel のファイルとして開けません（{error}）。パスワードで保護されているか、ファイルが壊れているかもしれません。"
)

# checks の文。
CHECK_TITLE = "見出しの始まりを {start} 行目とし、その上の {removed} 行を、表の題や注とみなして除きました。"
CHECK_MULTI_HEADER = "見出しを {start}〜{end} 行目の {count} 行とし、上下の見出しを「_」でつなぎました。"
CHECK_NO_HEADER = "見出しの行を決められなかったので、値のある最初の行を見出しにしました。"
CHECK_SPECIFIED_START = "見出しの始まりを、指定のとおり {start} 行目にしました。"
CHECK_SPECIFIED_RANGE = "見出しを、指定のとおり {start}〜{end} 行目にしました。"
CHECK_SPECIFIED_RANGE_ONE = "見出しを、指定のとおり {start} 行目にしました。"
CHECK_FOOTER = "表の下の {count} 行を、注や出典の行とみなして除きました。"
CHECK_EMPTY_NAMES = "見出しが空の列が {count} 個あったので、列の位置（「列B」や「列2」など）を名前にしました。"
CHECK_DUPLICATE_NAMES = "同じ見出しの列が {count} 種類あったので、2 つ目から「_2」などを加えて分けました。"
CHECK_MERGED = "結合したセルの値を、結合した範囲のすべてのセルに入れました（{count} か所）。"
CHECK_HEADER_LIKE_ROWS = "見出しと同じ値の行が {count} 行あります。表が二つ以上、縦に並んでいるかもしれません。"
CHECK_HIDDEN = "非表示のシートです。"
CHECK_ONE_COLUMN = "列が 1 つしかありません。区切りの文字が違うかもしれません。"
CHECK_NO_DATA = "データの行がありません（見出しの行だけです）。"

# 止まるときの文（標準エラーに「ERROR: 」に続けて出す）。
MSG_INPUT_MISSING = "入力のフォルダ（{path}）がありません。"
MSG_NO_TABLE = "表を一つも作れませんでした。表にしなかったファイルと理由は、次のとおりです。"
MSG_OUTPUT_CONTAINS_INPUT = (
    "出力のフォルダ（{path}）が、入力のフォルダと同じか、入力のフォルダを含んでいます。何も書いていません。"
)
MSG_OUTPUT_NOT_OURS = (
    "出力のフォルダ（{path}）に、表の一覧（tables.json）がありません。"
    "この道具が作ったフォルダではないかもしれないので、何も消さずに止めました。"
)
MSG_OUTPUT_IS_FILE = "出力のフォルダ（{path}）が、フォルダではなくファイルです。何も書いていません。"
MSG_HEADER_ROW_FORM = (
    "--header-row の指定（{spec}）の形が違います。"
    "「表の名前=行」か「表の名前=始めの行-終わりの行」の形で書いてください。"
)
MSG_HEADER_ROW_TABLE = "--header-row で指定した表（{table}）がありません。表の名前は、次のとおりです：{names}"
MSG_HEADER_ROW_RANGE = (
    "--header-row で指定した行（{row}）が、表（{table}）の値のある行の範囲（{first}〜{last} 行目）の外にあります。"
)
MSG_OUTPUT_IS_LINK = "出力のフォルダ（{path}）が、シンボリックリンクかジャンクションです。何も書いていません。"
MSG_OUTPUT_LISTING_BROKEN = (
    "出力のフォルダ（{path}）の表の一覧（tables.json）が読めないか、形が違います。"
    "この道具が作ったフォルダではないかもしれないので、何も消さずに止めました。"
)
MSG_OUTPUT_FOREIGN = (
    "出力のフォルダ（{path}）に、この道具が作っていないファイルかフォルダが {count} 個あります（{names}）。"
    "何も消さずに止めました。要らないものであれば消してから、もう一度動かしてください。"
)
#: 道具が作っていないものの名前を、文に並べる数の上限。
MAX_FOREIGN_NAMES = 10
MSG_UNWRITABLE = "表の CSV を書き込めません（{error}）。何も書き換えていません。"
MSG_SWAP_AND_RESTORE_FAILED = (
    "表の CSV を置き換える途中で止まり、元に戻すこともできませんでした（{error}）。"
    "前の表の CSV と表の一覧は、{backup} に残っています。"
)
MSG_UNEXPECTED = "想定していない誤りで止まりました（{error}）。何も書き換えていません。"

EPILOG = """\
終了番号:
  0  表を一つ以上書いた（表にしなかったものがあっても 0）。標準出力に、表の一覧
     （tables.json と同じ中身）を 1 行の JSON で出す。表にしなかったものは skipped
     に、道具が決めたことと確かめてほしいことは、表ごとの checks に書いてある。
  1  止まった。--output-dir は変えていない（前の表の CSV と表の一覧も、そのまま。
     置き換えにも、元に戻すことにも失敗したときだけは、前のものは退避フォルダにある）。
     標準エラーの「ERROR: 」で始まる文に従って直し、もう一度動かす。
     - 入力のフォルダが無い → --input-dir を確かめる
     - 表を一つも作れない → 並んだファイルと理由を見て、ファイルを置き直す
     - 出力のフォルダが入力のフォルダと同じか含む、ファイルである、シンボリック
       リンクかジャンクションである、tables.json の無いフォルダである、tables.json が
       読めないか形が違う → --output-dir に別の場所を指定する（中のものは消していない）
     - 出力のフォルダに、この道具が作っていないファイルかフォルダがある → 並んだ名前
       を見て、要らないものであれば消してから、もう一度動かす（道具は何も消していない）
     - --header-row の形が違う・表が無い・行が範囲の外 → 指定を直す
     - 書き込めない → 出力先に書き込めるか、ファイルを開いていないかを確かめる
     - 置き換えにも、元に戻すことにも失敗した → 示された退避フォルダに、前の表の CSV
       と表の一覧が残っている。出力先に書き込めるかを確かめてから、もう一度動かす
     - 想定していない誤り → 同じ指定でもう一度動かし、続くなら、出た文をそのまま
       開発者に伝える
"""


class StopError(Exception):
    """止まるときに送出する。message は標準エラーに出す文（値を含まない）。"""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------------------
# 読んだもの
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Merge:
    """結合の範囲（行と列は 0 から数える。終わりも含む）。"""

    row1: int
    col1: int
    row2: int
    col2: int


@dataclass
class Sheet:
    """表になりうる一つのまとまり（CSV のファイル一つ、または Excel のシート一つ）。"""

    source_file: str
    sheet: str | None
    is_excel: bool
    encoding: str | None
    is_hidden: bool
    cells: list[list[Any]]
    merges: list[Merge] = field(default_factory=list)
    base_name: str = ""


@dataclass(frozen=True)
class HeaderSpec:
    """--header-row の指定（行は 1 から数える）。end が None なら、終わりの行は指定していない。"""

    start: int
    end: int | None


def _skipped(source_file: str, sheet: str | None, reason: str) -> dict[str, Any]:
    return {"source_file": source_file, "sheet": sheet, "reason": reason}


def has_value(value: Any) -> bool:
    """値があるか。空白だけの文字は、値が無いとみなす。"""
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    return True


# ---------------------------------------------------------------------------
# CSV と TSV
# ---------------------------------------------------------------------------


def _decode(raw: bytes) -> tuple[str, str] | None:
    """utf-8-sig、cp932 の順に読む。どちらでも読めなければ None。"""
    for encoding in BOUNDARY_ENCODINGS:
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    return None


def _delimiter(text: str, suffix: str) -> str:
    """区切りの文字を決める。.tsv はタブ。.csv は先頭の行でタブがカンマより多ければタブ。"""
    if suffix == ".tsv":
        return "\t"
    head = text.splitlines()[:DELIMITER_SNIFF_LINES]
    tabs = sum(line.count("\t") for line in head)
    commas = sum(line.count(",") for line in head)
    return "\t" if tabs > commas else ","


def read_csv_file(path: Path) -> tuple[Sheet | None, dict[str, Any] | None]:
    """CSV か TSV を読み、(表になりうるもの, 表にしなかったもの) のどちらかを返す。"""
    name = path.name
    decoded = _decode(path.read_bytes())
    if decoded is None:
        return None, _skipped(name, None, REASON_UNDECODABLE)
    text, encoding = decoded
    try:
        rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=_delimiter(text, path.suffix.lower())))
    except csv.Error as exc:
        return None, _skipped(name, None, REASON_CSV_UNREADABLE.format(error=type(exc).__name__))
    width = max((len(row) for row in rows), default=0)
    cells: list[list[Any]] = [[*row, *([None] * (width - len(row)))] for row in rows]
    if not any(has_value(v) for row in cells for v in row):
        return None, _skipped(name, None, REASON_EMPTY_CSV)
    sheet = Sheet(name, None, False, encoding, False, cells, base_name=path.stem)
    return sheet, None


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------


def _read_worksheet(worksheet: Any) -> tuple[list[list[Any]], list[Merge]]:
    """シートのセルの値（保存されている計算の結果）と、結合の範囲を読む。

    範囲は、値の入ったセルだけから決める。書式だけのセル（値の無いセル）が遠くにあっても、
    そこまでは読まない。worksheet.max_row と max_column は書式だけのセルも数えるので使わず、
    シートが持っているセルだけを一度ずつ見る（値のあるセルの数に見合った時間で終わる）。
    """
    # openpyxl の Worksheet は、ファイルにあったセルを _cells（(行, 列) → セル）に持つ。
    # 公開の iter_rows は max_row × max_column の格子を回るので、遠い書式で遅くなる。
    # 空白だけの文字のセルも、値が無いとみなす（has_value）。遠くにあっても、範囲を広げない。
    valued = {key: cell.value for key, cell in worksheet._cells.items() if has_value(cell.value)}
    n_rows = max((row for row, _ in valued), default=0)
    n_cols = max((col for _, col in valued), default=0)
    cells: list[list[Any]] = [[None] * n_cols for _ in range(n_rows)]
    for (row, col), value in valued.items():
        cells[row - 1][col - 1] = value
    # 左上のセルが値の範囲の外にある結合は、入れる値が無く、見出しの決め方にもかからないので除く。
    merges = [
        Merge(r.min_row - 1, r.min_col - 1, r.max_row - 1, r.max_col - 1)
        for r in worksheet.merged_cells.ranges
        if r.min_row <= n_rows and r.min_col <= n_cols
    ]
    return cells, merges


def read_excel_file(path: Path) -> tuple[list[Sheet], list[dict[str, Any]]]:
    """Excel のファイルを読み、シートごとに、表になりうるものと表にしなかったものを返す。"""
    name = path.name
    try:
        import openpyxl

        with warnings.catch_warnings():
            # openpyxl の警告は標準エラーに出る。中身に値が入ることがあるので、出さない。
            warnings.simplefilter("ignore")
            workbook = openpyxl.load_workbook(path, data_only=True)
            read = [(ws.title, ws.sheet_state != "visible", *_read_worksheet(ws)) for ws in workbook.worksheets]
    except Exception as exc:  # noqa: BLE001 -- 開けない理由は様々。説明の文は値を含みうるので、クラス名だけを書く
        return [], [_skipped(name, None, REASON_EXCEL_UNREADABLE.format(error=type(exc).__name__))]
    sheets: list[Sheet] = []
    skipped: list[dict[str, Any]] = []
    for title, is_hidden, cells, merges in read:
        if not any(has_value(v) for row in cells for v in row):
            skipped.append(_skipped(name, title, REASON_EMPTY_SHEET))
            continue
        sheets.append(Sheet(name, title, True, None, is_hidden, cells, merges))
    for sheet in sheets:
        sheet.base_name = path.stem if len(sheets) == 1 else f"{path.stem}_{sheet.sheet}"
    return sheets, skipped


# ---------------------------------------------------------------------------
# 入力のフォルダ
# ---------------------------------------------------------------------------


def _is_ignored(name: str) -> bool:
    return name.startswith(IGNORED_PREFIXES) or name.casefold() in IGNORED_NAMES


def collect(input_dir: Path, output_dir: Path) -> tuple[list[Sheet], list[dict[str, Any]]]:
    """入力のフォルダの直下を、ファイル名の順に読む。

    Returns:
        (表になりうるもの, 表にしなかったもの)。どちらも、ファイル名の順、同じファイルの
        中ではシートの順に並ぶ。
    """
    sheets: list[Sheet] = []
    skipped: list[dict[str, Any]] = []
    for name in sorted(os.listdir(input_dir)):
        path = input_dir / name
        if _is_ignored(name) or path == output_dir:
            continue
        if path.is_dir():
            skipped.append(_skipped(name, None, REASON_SUBFOLDER))
            continue
        suffix = path.suffix.lower()
        if suffix in CSV_SUFFIXES:
            sheet, skip = read_csv_file(path)
            sheets.extend([sheet] if sheet else [])
            skipped.extend([skip] if skip else [])
        elif suffix in EXCEL_SUFFIXES:
            found, skips = read_excel_file(path)
            sheets.extend(found)
            skipped.extend(skips)
        elif suffix == ".xls":
            skipped.append(_skipped(name, None, REASON_XLS))
        else:
            skipped.append(_skipped(name, None, REASON_OTHER))
    return sheets, skipped


# ---------------------------------------------------------------------------
# 表の名前
# ---------------------------------------------------------------------------


def _clean_name(name: str) -> str:
    """使えない文字を「_」にし、前後の空白と、末尾の「.」を除く。"""
    replaced = "".join("_" if c in _UNUSABLE_CHARS or ord(c) < 32 or ord(c) == 127 else c for c in name)
    previous = None
    while previous != replaced:
        previous = replaced
        replaced = replaced.strip().rstrip(".")
    return replaced


def table_base_name(raw: str) -> str:
    """表の名前の元（重なりを除く前）を作る。何も残らなければ「表」。"""
    name = _clean_name(_clean_name(raw)[:MAX_NAME_LENGTH])
    return name or FALLBACK_NAME


def assign_names(sheets: list[Sheet]) -> list[str]:
    """表の名前を、並びの順に決める。大文字と小文字を区別せずに重なれば「_2」などを加える。"""
    used: set[str] = set()
    names: list[str] = []
    for sheet in sheets:
        base = table_base_name(sheet.base_name)
        candidate = base
        number = 2
        while candidate.casefold() in used:
            suffix = f"_{number}"
            candidate = base[: MAX_NAME_LENGTH - len(suffix)] + suffix
            number += 1
        used.add(candidate.casefold())
        names.append(candidate)
    return names


# ---------------------------------------------------------------------------
# 値を文字にする
# ---------------------------------------------------------------------------


def format_excel_value(value: Any) -> str:
    """Excel のセルの値を、決まった書き方の文字にする。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, dt.datetime):
        if value.time() == dt.time(0, 0, 0):
            return value.strftime("%Y-%m-%d")
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, dt.date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, dt.time):
        return value.strftime("%H:%M:%S")
    return str(value)


def format_value(value: Any, is_excel: bool) -> str:
    """セルの値を、表の CSV に書く文字にする。CSV の値は、読んだ文字のまま。"""
    if is_excel:
        return format_excel_value(value)
    return "" if value is None else str(value)


# ---------------------------------------------------------------------------
# 表の形のそろえ方
# ---------------------------------------------------------------------------


@dataclass
class Layout:
    """値のある行と列（0 から数える、元のファイルでの位置）。"""

    rows: list[int]
    cols: list[int]


def value_layout(cells: list[list[Any]]) -> Layout:
    """どの値も無い行と列を除いた、残る行と列を返す。"""
    rows = [r for r, row in enumerate(cells) if any(has_value(v) for v in row)]
    width = max((len(row) for row in cells), default=0)
    cols = [c for c in range(width) if any(c < len(row) and has_value(row[c]) for row in cells)]
    return Layout(rows, cols)


def _count_values(row: list[Any], cols: list[int]) -> int:
    return sum(1 for c in cols if has_value(row[c]))


def detect_header_start(cells: list[list[Any]], layout: Layout) -> int | None:
    """見出しの始めの行を探す。当たる行が無ければ None。"""
    n_cols = len(layout.cols)
    needed = 1 if n_cols == 1 else max(2, -(-n_cols // 2))
    for r in layout.rows[:HEADER_SEARCH_ROWS]:
        if _count_values(cells[r], layout.cols) >= needed:
            return r
    return None


def detect_header_end(start: int, merges: list[Merge], layout: Layout) -> int:
    """結合から、見出しの終わりの行を決める（Excel だけ）。"""
    limit = min(start + MAX_HEADER_ROWS - 1, layout.rows[-1])
    end = start
    row = start
    while row <= end:
        for merge in merges:
            if merge.row1 != row or not any(merge.col1 <= c <= merge.col2 for c in layout.cols):
                continue
            if merge.row2 > merge.row1:
                end = max(end, merge.row2)
            if merge.col2 > merge.col1:
                end = max(end, row + 1)
        end = min(end, limit)
        row += 1
    return end


def fill_merges(sheet: Sheet, layout: Layout) -> list[list[Any]]:
    """結合した範囲のすべてのセルに、左上のセルの値を入れた写しを返す。"""
    filled = [list(row) for row in sheet.cells]
    for merge in sheet.merges:
        value = sheet.cells[merge.row1][merge.col1]
        if not has_value(value):
            continue
        # 値のある行と列だけを回る（結合が、値の範囲の外まで広がっていても、外は回らない）。
        for r in (r for r in layout.rows if merge.row1 <= r <= merge.row2):
            for c in (c for c in layout.cols if merge.col1 <= c <= merge.col2):
                filled[r][c] = value
    return filled


def count_footer_rows(cells: list[list[Any]], data_rows: list[int], cols: list[int]) -> int:
    """表の下の、注や出典の行の数を、下から数える。"""
    count = 0
    for r in reversed(data_rows):
        values = [cells[r][c] for c in cols if has_value(cells[r][c])]
        if len(values) != 1 or not isinstance(values[0], str):
            break
        if not _FOOTER_PATTERN.match(values[0].strip()):
            break
        count += 1
    return count


def _position_name(col: int, is_excel: bool) -> str:
    if is_excel:
        from openpyxl.utils import get_column_letter

        return f"列{get_column_letter(col + 1)}"
    return f"列{col + 1}"


def column_names(
    filled: list[list[Any]], header_rows: list[int], cols: list[int], is_excel: bool
) -> tuple[list[str], int, int]:
    """列の名前を決める。

    Returns:
        (列の名前, 名前が空だった列の数, 同じ名前が重なった種類の数)。
    """
    raw: list[str] = []
    n_empty = 0
    for c in cols:
        parts: list[str] = []
        for r in header_rows:
            text = format_value(filled[r][c], is_excel).replace("\r", "").replace("\n", "").strip()
            if text and (not parts or parts[-1] != text):
                parts.append(text)
        if not parts:
            n_empty += 1
            raw.append(_position_name(c, is_excel))
        else:
            raw.append("_".join(parts))
    names: list[str] = []
    used = set(raw)
    seen: dict[str, int] = {}
    duplicated: set[str] = set()
    for name in raw:
        if name not in seen:
            seen[name] = 1
            names.append(name)
            continue
        duplicated.add(name)
        number = seen[name] + 1
        while f"{name}_{number}" in used:
            number += 1
        seen[name] = number
        used.add(f"{name}_{number}")
        names.append(f"{name}_{number}")
    return names, n_empty, len(duplicated)


def count_merged_in_data(sheet: Sheet, data_rows: list[int], cols: list[int]) -> int:
    """データの行にかかり、値を入れた結合の数。"""
    count = 0
    for merge in sheet.merges:
        if not has_value(sheet.cells[merge.row1][merge.col1]):
            continue
        touches_rows = any(merge.row1 <= r <= merge.row2 for r in data_rows)
        touches_cols = any(merge.col1 <= c <= merge.col2 for c in cols)
        if touches_rows and touches_cols:
            count += 1
    return count


@dataclass
class HeaderChoice:
    """見出しの行の決め方の結果（行は 0 から数える）。"""

    start: int
    end: int
    is_detected: bool
    spec: HeaderSpec | None


def choose_header(sheet: Sheet, layout: Layout, spec: HeaderSpec | None, table: str) -> HeaderChoice:
    """見出しの始めと終わりの行を決める。指定が値のある行の範囲の外なら止まる。"""
    if spec is not None:
        first, last = layout.rows[0] + 1, layout.rows[-1] + 1
        end = spec.end if spec.end is not None else spec.start
        for row in (spec.start, end):
            if not first <= row <= last:
                raise StopError(MSG_HEADER_ROW_RANGE.format(row=row, table=table, first=first, last=last))
        start = spec.start - 1
        if spec.end is not None:
            return HeaderChoice(start, spec.end - 1, True, spec)
        end0 = detect_header_end(start, sheet.merges, layout) if sheet.is_excel else start
        return HeaderChoice(start, end0, True, spec)
    detected = detect_header_start(sheet.cells, layout)
    start = detected if detected is not None else layout.rows[0]
    end0 = detect_header_end(start, sheet.merges, layout) if sheet.is_excel else start
    return HeaderChoice(start, end0, detected is not None, None)


@dataclass
class Table:
    """そろえた表。値は文字にしてある。"""

    names: list[str]
    data: list[list[str]]
    entry: dict[str, Any]


def _header_checks(choice: HeaderChoice, n_above: int) -> list[str]:
    checks: list[str] = []
    start, end = choice.start + 1, choice.end + 1
    if n_above > 0:
        checks.append(CHECK_TITLE.format(start=start, removed=n_above))
    if end > start:
        checks.append(CHECK_MULTI_HEADER.format(start=start, end=end, count=end - start + 1))
    if not choice.is_detected:
        checks.append(CHECK_NO_HEADER)
    if choice.spec is None:
        return checks
    if choice.spec.end is None:
        # 始めの行だけの指定。道具が広げたときは、上の「見出しを 2 行以上にした」の文も入っている。
        checks.append(CHECK_SPECIFIED_START.format(start=start))
    elif end > start:
        checks.append(CHECK_SPECIFIED_RANGE.format(start=start, end=end))
    else:
        checks.append(CHECK_SPECIFIED_RANGE_ONE.format(start=start))
    return checks


def build_table(sheet: Sheet, table: str, spec: HeaderSpec | None) -> Table:
    """一つのまとまりを、表にそろえる（仕様の手順 1〜8）。"""
    layout = value_layout(sheet.cells)
    choice = choose_header(sheet, layout, spec, table)
    header_rows = [r for r in layout.rows if choice.start <= r <= choice.end]
    n_above = sum(1 for r in layout.rows if r < choice.start)
    data_rows = [r for r in layout.rows if r > choice.end]
    n_footer = count_footer_rows(sheet.cells, data_rows, layout.cols)
    data_rows = data_rows[: len(data_rows) - n_footer]

    filled = fill_merges(sheet, layout) if sheet.is_excel else sheet.cells
    # 題や注の行を除いたあとで、値が無くなった列も除く。
    cols = [c for c in layout.cols if any(has_value(filled[r][c]) for r in (*header_rows, *data_rows))]
    names, n_empty, n_duplicated = column_names(filled, header_rows, cols, sheet.is_excel)
    data = [[format_value(filled[r][c], sheet.is_excel) for c in cols] for r in data_rows]
    header_values = [[format_value(filled[r][c], sheet.is_excel) for c in cols] for r in header_rows]
    n_header_like = sum(1 for row in data if row in header_values)
    n_merged = count_merged_in_data(sheet, data_rows, cols) if sheet.is_excel else 0

    checks = _header_checks(choice, n_above)
    for count, template in (
        (n_footer, CHECK_FOOTER),
        (n_empty, CHECK_EMPTY_NAMES),
        (n_duplicated, CHECK_DUPLICATE_NAMES),
        (n_merged, CHECK_MERGED),
        (n_header_like, CHECK_HEADER_LIKE_ROWS),
    ):
        if count > 0:
            checks.append(template.format(count=count))
    if sheet.is_hidden:
        checks.append(CHECK_HIDDEN)
    if not sheet.is_excel and len(cols) == 1:
        checks.append(CHECK_ONE_COLUMN)
    if not data:
        checks.append(CHECK_NO_DATA)

    entry = {
        "table": table,
        "csv": f"{table}.csv",
        "source_file": sheet.source_file,
        "sheet": sheet.sheet,
        "source_encoding": sheet.encoding,
        "header_rows": [choice.start + 1, choice.end + 1],
        "n_rows": len(data),
        "n_cols": len(cols),
        "checks": checks,
    }
    return Table(names, data, entry)


# ---------------------------------------------------------------------------
# 引数
# ---------------------------------------------------------------------------


def parse_header_specs(specs: list[str]) -> dict[str, HeaderSpec]:
    """--header-row の指定を読む。形が違えば止まる。同じ表を二度指定したときは、後のものを使う。"""
    parsed: dict[str, HeaderSpec] = {}
    for spec in specs:
        table, sep, rows = spec.rpartition("=")
        match = _ROWS_PATTERN.match(rows)
        if not sep or not table or match is None:
            raise StopError(MSG_HEADER_ROW_FORM.format(spec=spec))
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) is not None else None
        if start < 1 or (end is not None and end < start):
            raise StopError(MSG_HEADER_ROW_FORM.format(spec=spec))
        parsed[table] = HeaderSpec(start, end)
    return parsed


def resolve_output_dir(raw: str) -> Path:
    """--output-dir を絶対パスにする。親のフォルダだけを解き、最後の名前のリンクは解かない。

    最後の名前がシンボリックリンクかジャンクションであることを、あとで確かめるためである。
    """
    path = Path(os.path.abspath(raw))
    if not path.name:  # ドライブやルートそのもの
        return path
    return path.parent.resolve() / path.name


def _is_junction_by_reparse_tag(path: Path) -> bool:
    """lstat の再解析点の印が、ジャンクションの印か。lstat できなければ、ジャンクションではない。

    os.path.isjunction の無い Python（3.10・3.11）のための判定。ジャンクション以外の
    再解析点（OneDrive のファイルなど）は、ジャンクションとみなさない。
    """
    try:
        tag = getattr(os.lstat(path), "st_reparse_tag", 0)  # Windows でだけ持つ
    except OSError:
        return False
    return tag == IO_REPARSE_TAG_MOUNT_POINT


def _is_link(path: Path) -> bool:
    """シンボリックリンクかジャンクション（Windows）か。リンクの先は見ない。"""
    if path.is_symlink():
        return True
    is_junction = getattr(os.path, "isjunction", None)  # Python 3.12 から
    if is_junction is not None:
        return bool(is_junction(path))
    return _is_junction_by_reparse_tag(path)


def _listed_csv_names(output_dir: Path) -> set[str] | None:
    """前に道具が書いた tables.json の、tables の csv の名前を返す。読めないか、形が違えば None。

    tables.json は、リンクでない、ふつうのファイルであることも求める（リンクの先は読まない）。
    """
    listing_path = output_dir / LISTING_NAME
    if _is_link(listing_path):
        return None
    try:
        listing = json.loads(listing_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    tables = listing.get("tables") if isinstance(listing, dict) else None
    if not isinstance(tables, list):
        return None
    names: set[str] = set()
    for entry in tables:
        if not isinstance(entry, dict) or not isinstance(entry.get("csv"), str):
            return None
        names.add(entry["csv"])
    return names


def _foreign_names(output_dir: Path, listed: set[str]) -> list[str]:
    """出力のフォルダの直下で、道具が作っていないものの名前を、名前の順に返す。中身は読まない。

    道具が作るのは、tables.json と、そこに挙がった表の CSV（ふつうのファイル）だけである。
    名前が挙がっていても、フォルダやリンクは、道具が作ったものではない。
    """
    foreign: list[str] = []
    for name in os.listdir(output_dir):
        path = output_dir / name
        is_ours = name == LISTING_NAME or (name in listed and path.is_file() and not _is_link(path))
        if not is_ours:
            foreign.append(name)
    return sorted(foreign)


def check_output_contents(output_dir: Path) -> None:
    """すでにある出力のフォルダが、この道具が作ったものだけかを確かめる。違えば止まる。

    書き出しの前と、前のフォルダを退避する直前の二度、呼ぶ。
    """
    if _is_link(output_dir):
        raise StopError(MSG_OUTPUT_IS_LINK.format(path=output_dir))
    if not output_dir.exists():
        return
    if not output_dir.is_dir():
        raise StopError(MSG_OUTPUT_IS_FILE.format(path=output_dir))
    if not (output_dir / LISTING_NAME).is_file():
        raise StopError(MSG_OUTPUT_NOT_OURS.format(path=output_dir))
    listed = _listed_csv_names(output_dir)
    if listed is None:
        raise StopError(MSG_OUTPUT_LISTING_BROKEN.format(path=output_dir))
    foreign = _foreign_names(output_dir, listed)
    if foreign:
        shown = "、".join(foreign[:MAX_FOREIGN_NAMES]) + ("、ほか" if len(foreign) > MAX_FOREIGN_NAMES else "")
        raise StopError(MSG_OUTPUT_FOREIGN.format(path=output_dir, count=len(foreign), names=shown))


def check_folders(input_dir: Path, output_dir: Path) -> None:
    """入力と出力のフォルダを確かめる。何か当たれば、何も書かず、何も消さずに止まる。

    output_dir は、resolve_output_dir で作ったもの（最後の名前のリンクは解いていない）。
    """
    if not input_dir.is_dir():
        raise StopError(MSG_INPUT_MISSING.format(path=input_dir))
    if _is_link(output_dir):
        raise StopError(MSG_OUTPUT_IS_LINK.format(path=output_dir))
    if output_dir.exists() and not output_dir.is_dir():
        raise StopError(MSG_OUTPUT_IS_FILE.format(path=output_dir))
    if output_dir == input_dir or output_dir in input_dir.parents:
        raise StopError(MSG_OUTPUT_CONTAINS_INPUT.format(path=output_dir))
    check_output_contents(output_dir)


# ---------------------------------------------------------------------------
# 書き出し
# ---------------------------------------------------------------------------


def _write_table_csv(path: Path, table: Table) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(table.names)
        writer.writerows(table.data)


def _unique_sibling(parent: Path, prefix: str) -> Path:
    """parent の中の、まだ無い名前のパスを返す（作って消すことで、名前を確保する）。"""
    path = Path(tempfile.mkdtemp(dir=parent, prefix=prefix))
    path.rmdir()
    return path


def write_output(output_dir: Path, tables: list[Table], listing_text: str) -> None:
    """一時フォルダに書いてから、--output-dir と置き換える。

    Raises:
        StopError: 書き込めない。一時フォルダは消し、--output-dir は変えない。
    """
    parent = output_dir.parent
    prefix = f".{output_dir.name}.prepare_tables-"
    try:
        parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(dir=parent, prefix=prefix))
    except OSError as exc:
        raise StopError(MSG_UNWRITABLE.format(error=type(exc).__name__)) from None
    try:
        for table in tables:
            _write_table_csv(staging / table.entry["csv"], table)
        (staging / LISTING_NAME).write_bytes(listing_text.encode("utf-8"))
        _swap_in(staging, output_dir, prefix)
    except BaseException as exc:
        # staging は、この道具が作り、この道具が書いたものだけを入れた一時フォルダである。
        shutil.rmtree(staging, ignore_errors=True)
        if isinstance(exc, OSError):
            raise StopError(MSG_UNWRITABLE.format(error=type(exc).__name__)) from None
        raise


def _swap_in(staging: Path, output_dir: Path, prefix: str) -> None:
    """書き終えた一時フォルダを、--output-dir に置き換える。失敗したら、前のものを戻す。

    退避の直前に、前のフォルダが、この道具が作ったものだけであることを、もう一度確かめる
    （check_output_contents）。消すのは、退避した前のフォルダの中の、tables.json と、そこに
    挙がった表の CSV（ふつうのファイル）だけで、フォルダごと消すことはしない。

    Raises:
        StopError: 確かめに当たった（何も変えていない）、または置き換えと戻しの両方に失敗した。
        OSError: 置き換えに失敗し、前のものは戻した。
    """
    check_output_contents(output_dir)
    if not os.path.lexists(output_dir):
        os.rename(staging, output_dir)
        return
    listed = _listed_csv_names(output_dir) or set()
    backup = _unique_sibling(output_dir.parent, prefix)
    os.rename(output_dir, backup)
    try:
        os.rename(staging, output_dir)
    except OSError as swap_error:
        try:
            os.rename(backup, output_dir)
        except OSError:
            raise StopError(
                MSG_SWAP_AND_RESTORE_FAILED.format(error=type(swap_error).__name__, backup=backup)
            ) from None
        raise
    _remove_backup(backup, listed)


def _remove_backup(backup: Path, listed: set[str]) -> None:
    """退避した前のフォルダから、道具が作ったものだけを消し、空になればフォルダも消す。

    消せないもの（確かめたあとに置かれたものなど）があれば、そのまま残す。新しい表は
    そろっており、名前が「.」で始まるので、次に動かしても読まない。
    """
    # 名前は、退避したフォルダの直下に実際にあるものから取る（一覧の csv に「..」などが
    # 書かれていても、フォルダの外は指さない）。
    for name in sorted(os.listdir(backup)):
        path = backup / name
        is_ours = name == LISTING_NAME or name in listed
        if is_ours and path.is_file() and not _is_link(path):
            with contextlib.suppress(OSError):
                path.unlink()
    with contextlib.suppress(OSError):
        backup.rmdir()


# ---------------------------------------------------------------------------
# 本体
# ---------------------------------------------------------------------------


def _no_table_message(skipped: list[dict[str, Any]]) -> str:
    lines = [MSG_NO_TABLE]
    for item in skipped:
        where = f"{item['source_file']}（{item['sheet']}）" if item["sheet"] is not None else item["source_file"]
        lines.append(f"  {where}：{item['reason']}")
    return "\n".join(lines)


def run(input_dir: Path, output_dir: Path, header_rows: list[str]) -> str:
    """表をそろえて書き出し、標準出力に出す 1 行の JSON を返す。止まるときは StopError。"""
    check_folders(input_dir, output_dir)
    specs = parse_header_specs(header_rows)
    sheets, skipped = collect(input_dir, output_dir)
    names = assign_names(sheets)
    for table in specs:
        if table not in names:
            raise StopError(MSG_HEADER_ROW_TABLE.format(table=table, names="、".join(names)))
    if not sheets:
        raise StopError(_no_table_message(skipped))
    tables = [build_table(sheet, name, specs.get(name)) for sheet, name in zip(sheets, names, strict=True)]
    listing = {"tables": [t.entry for t in tables], "skipped": skipped}
    # 書き出す前に JSON にしておく。ここで失敗すれば、何も書かずに止まる。
    listing_text = json.dumps(listing, ensure_ascii=False, indent=2) + "\n"
    stdout_text = json.dumps(listing, ensure_ascii=False)
    write_output(output_dir, tables, listing_text)
    return stdout_text


def _force_utf8_streams() -> None:
    """標準出力・標準エラーを UTF-8 にする（cp932 の Windows で文字化けさせないため）。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            # 切り替えられない流れ（テストで包んだ流れなど）はそのまま使う。
            pass


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="prepare_tables.py",
        description=(
            "課長が置いたファイル（.csv、.tsv、.xlsx、.xlsm）を、表ごとの CSV（BOM のある UTF-8）と、"
            "表の一覧（tables.json）にそろえる。Excel はシートごとに一つの表にする。"
            "セルの値と列の名前は、画面にも表の一覧にも出さない。"
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input-dir", required=True, metavar="DIR", help="課長がファイルを置いたフォルダ（直下だけを読む）。"
    )
    parser.add_argument(
        "--output-dir",
        required=True,
        metavar="DIR",
        help=(
            "表の CSV と tables.json を書くフォルダ。前に作ったものは置き換える。"
            "tables.json の無いフォルダ、tables.json が読めないフォルダ、この道具が作っていないものがある"
            "フォルダ、シンボリックリンクかジャンクションには書かない。"
        ),
    )
    parser.add_argument(
        "--header-row",
        action="append",
        default=[],
        metavar="表の名前=行",
        help=(
            "見出しの行を指定する（表ごとに一つ、何度でも書ける）。2 行以上は「表の名前=始めの行-終わりの行」。"
            "行は元のファイルでの番号（1 から数える）。表の名前と行は、最後の「=」で分ける。"
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """prepare_tables の入口。

    Returns:
        0＝表を一つ以上書いた／1＝止まった（--output-dir は変えていない）。
    """
    _force_utf8_streams()
    args = _parse_args(argv)
    try:
        stdout_text = run(Path(args.input_dir).resolve(), resolve_output_dir(args.output_dir), args.header_row)
    except StopError as exc:
        print(f"ERROR: {exc.message}", file=sys.stderr)
        return EXIT_STOPPED
    except Exception as exc:  # noqa: BLE001 -- 説明の文に値が入りうるので、クラスの名前だけを出す
        print(f"ERROR: {MSG_UNEXPECTED.format(error=type(exc).__name__)}", file=sys.stderr)
        return EXIT_STOPPED
    print(stdout_text)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
