"""figkit — 図の始めと仕上げを受け持つ道具。

受け持つこと: 共通の設定、図の大きさ、色と目盛の書式、列名を図に書く形への変換、縦軸のタイトルの縦書き、
凡例と注記を枠の外の決まった位置に置くこと、保存、保存のときの確かめ。
受け持たないこと: どの図を、どう描くか（data-scientist が matplotlib で書く）。

決まりは rules/visualization.md が定める。使い方は、その「道具の使い方」にある。
確かめの結果は、data-scientist が読めるように、標準出力に出す。図に書いた文字の中身は、
出さない（図の文字には、データの値が入ることがある）。
読み込むと、matplotlib の描画先を、画面の要らないもの（Agg）に決める。
"""

from __future__ import annotations

import os
import re
import unicodedata
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.artist import Artist
from matplotlib.axes import Axes
from matplotlib.container import BarContainer
from matplotlib.figure import Figure
from matplotlib.legend import Legend
from matplotlib.text import Text

# ---- 決まった値（rules/visualization.md が定める値）----
WIDTH = 6.8  # 図の幅（インチ）。報告書の本文の幅
STD_HEIGHT = 4.25  # 標準の高さ
MAX_HEIGHT = 5.9  # 高さの上限
# 凡例と注記を含めた高さの上限。報告書を書き出す道具（Word、PDF）が、本文の幅に合わせて
# 載せたときにも、図の高さの上限（240mm）に収まる値。
MAX_TOTAL_HEIGHT = 9.3
MAX_HEIGHT_LABELS = 9.0  # すべての行にラベルを書く図で、ラベルが重なるときだけの上限
MAX_COLS = 2  # 横に並べるパネルの上限
SMALL_PANEL_H = 1.5  # パネル 1 個の高さがこれより小さいと、知らせる（インチ）
SMALL_PANEL_W = 2.2  # パネル 1 個の幅がこれより小さいと、知らせる（インチ）
HEADROOM = 1.15  # 値ラベルを書く図の、量を表す軸の上限（最大値に掛ける）
TAB10 = [matplotlib.colors.to_hex(c) for c in matplotlib.colormaps["tab10"].colors]

C_POS = "#1f77b4"
C_NEG = "#d62728"
C_THIRD = "#2ca02c"
C_MUTED = "#999999"
C_EMPHASIS = "#ff7f0e"
CMAP_DIV = "RdBu"

_RC = {
    "figure.dpi": 100,
    "savefig.dpi": 300,
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "legend.fontsize": 9,
    "axes.labelpad": 8,
    "axes.linewidth": 1.0,
    "axes.edgecolor": "#333333",
    "xtick.color": "#333333",
    "ytick.color": "#333333",
    "xtick.labelcolor": "black",
    "ytick.labelcolor": "black",
    "axes.grid": True,
    "grid.linestyle": "-",
    "grid.linewidth": 0.5,
    "grid.alpha": 0.3,
    "axes.axisbelow": True,
    "axes.spines.top": False,
    "axes.spines.right": False,
}

Report = dict[str, list[str]]
LegendSpec = tuple[list[Artist], list[str], str | None]  # 凡例の (印, 名前, 見出し)
_MOVED_LEGEND = "凡例を、グラフの枠の下に移しました"
_DROPPED_LEGEND_TITLE = "凡例の見出しは、凡例ごとに違うので、外しました"


# 目盛と値ラベルの書式。ax.yaxis.set_major_formatter(fk.FMT_NUM) の形で使う。
# 関数のまま渡すと、matplotlib が、軸ごとに新しい Formatter を作る（一つの Formatter を、
# 複数の軸で使い回さない）。
def FMT_NUM(value: float, _pos: int | None = None) -> str:
    """桁区切りの数字（12,345）。"""
    return f"{value:,.0f}"


def FMT_PCT(value: float, _pos: int | None = None) -> str:
    """% の数字（12%）。"""
    return f"{value:,.0f}%"


def FMT_ABS(value: float, _pos: int | None = None) -> str:
    """符号を外した、桁区切りの数字（左右に並べる棒の目盛）。"""
    return f"{abs(value):,.0f}"


_NOTE_PT = 8
_GAP_IN = 0.12  # 凡例・注記と、その上にあるものとの間隔（インチ）
_MARGIN_IN = 0.10  # 図の左右と下の余白（インチ）


def _apply_style() -> None:
    try:
        import japanize_matplotlib  # noqa: F401
    except ImportError:  # pragma: no cover
        import platform

        fonts = {"Darwin": "Hiragino Sans", "Windows": "Meiryo", "Linux": "IPAexGothic"}
        matplotlib.rcParams["font.family"] = fonts.get(platform.system(), "sans-serif")
    matplotlib.rcParams.update(_RC)


def fig_height(
    n_categories: int, label_lines: int = 1, panels: int = 1, all_labels: bool = True
) -> float:
    """行が縦に並ぶ図の高さ（インチ）。"""
    h = 2.2 + 0.30 * n_categories * (1 + 0.35 * (label_lines - 1)) + 1.0 * (panels - 1)
    h = min(max(STD_HEIGHT, h), MAX_HEIGHT)
    if all_labels:
        need = n_categories * (0.15 * label_lines + 0.04) / 0.77
        h = max(h, min(need, MAX_HEIGHT_LABELS))
    return h


def heatmap_size(n_cols: int, n_rows: int) -> tuple[float, float]:
    cell_w = WIDTH * 0.73 / n_cols
    row_h = min(cell_w, 0.55)
    h = min(n_rows * row_h / 0.77, MAX_HEIGHT)
    need = n_rows * 0.19 / 0.77
    return (WIDTH, max(h, min(need, MAX_HEIGHT_LABELS)))


def new_figure(
    nrows: int = 1,
    ncols: int = 1,
    *,
    rows: int | None = None,
    label_lines: int = 1,
    all_labels: bool = True,
    heatmap: tuple[int, int] | None = None,
    height: float | None = None,
    **subplot_kw: Any,
) -> tuple[Figure, Any]:
    """共通の設定を入れて、決まった大きさの図を始める。幅は 6.8 インチ。

    nrows, ncols : パネルの数。横に並べるのは 2 個まで
    rows    : 行が縦に並ぶ図（横棒など）の行数。高さを式で決める
    heatmap : (列数, 行数)。ヒートマップの大きさを式で決める
    height  : 高さを自分で決めるとき（上限は 5.9 インチ）
    """
    if ncols > MAX_COLS:
        raise ValueError(
            f"パネルを横に {ncols} 個並べようとしました。横に並べるのは {MAX_COLS} 個までです。"
            "縦に並べる、図を分ける、区分を行に並べた 1 枚にする、載せるものを絞る、などの形に変えてください"
            "（rules/visualization.md「1 枚の図に入れる量」）"
        )
    _apply_style()
    if heatmap is not None:
        size = heatmap_size(*heatmap)
    elif rows is not None:
        size = (WIDTH, fig_height(rows, label_lines, nrows, all_labels))
    elif height is not None:
        size = (WIDTH, min(height, MAX_HEIGHT))
    elif nrows == 1:
        size = (WIDTH, STD_HEIGHT)
    else:
        size = (WIDTH, min(MAX_HEIGHT + 1.9 * (nrows - 2), MAX_HEIGHT_LABELS))
    fig, axes = plt.subplots(
        nrows, ncols, figsize=size, layout="constrained", **subplot_kw
    )
    fig._fk = {"notes": [], "legend": None, "base_h": size[1]}
    return fig, axes


def note(fig: Figure, text: str) -> None:
    """注記を足す。保存のときに、図の左下（凡例の下）に置かれる。"""
    text = text.strip()
    fig._fk["notes"].append(text if text.startswith("※") else "※ " + text)


def legend(
    fig: Figure,
    handles: list | None = None,
    labels: list[str] | None = None,
    title: str | None = None,
) -> None:
    """図に 1 個の凡例を頼む。保存のときに、グラフの枠の下の中央に置かれる。"""
    fig._fk["legend"] = {"handles": handles, "labels": labels, "title": title}


# 縦に並べるときに、向きを変える記号（横書きの記号 → 縦書きの記号）
_VERT = dict(zip("（）()ー〜~「」", "︵︶︵︶｜≀≀﹁﹂"))


def vertical(text: str) -> str:
    """横書きの文字を、縦に並べた文字にする（半角の英数字の並びは、まとめて 1 行にする）。"""
    out, buf = [], ""
    for ch in text:
        if ch in "\n":
            continue
        narrow = unicodedata.east_asian_width(ch) in ("Na", "H") and ch not in "()~ "
        if narrow:
            buf += ch
            continue
        if buf:
            out.append(buf)
            buf = ""
        if ch in " 　":
            continue
        out.append(_VERT.get(ch, ch))
    if buf:
        out.append(buf)
    return "\n".join(out)


def text_color_on(color: Any) -> str:
    """地の色の上に書く文字の色（明るさ 0.55 未満なら白、以上なら黒）。"""
    r, g, b = matplotlib.colors.to_rgb(color)
    return "white" if 0.299 * r + 0.587 * g + 0.114 * b < 0.55 else "black"


def wrap_label(text: str) -> str:
    """長いラベルを 2 行に折り返す（括弧の前、読点・中黒のあと、助詞のあと、の順に切る場所を探す）。"""
    if "\n" in text or len(text) < 6:
        return text
    n = len(text)
    k = text.find("（")
    if 2 < k < n - 1:
        return text[:k] + "\n" + text[k:]
    best = None
    for marks in ("、・", "のをにでとが"):
        cands = [
            i + 1
            for i, ch in enumerate(text[:-1])
            if ch in marks and i + 1 > 3 and n - (i + 1) > 3
        ]
        if cands:
            best = min(cands, key=lambda i: abs(i - n / 2))
            break
    if best is None:
        best = (n + 1) // 2
    return text[:best] + "\n" + text[best:]


def column_label(column: str) -> str:
    """列名を、図に書く形にする（「居住地区_統一」→「居住地区（統一）」）。

    「_」より後ろを「（ ）」でくくる。「_」が二つ以上あるときは、二つ目からの区切りを「・」にする
    （「年代_区分_2」→「年代（区分・2）」）。「_」の前か後ろに文字が無い名前（「割合_」「a__b」など）は、
    そのまま返す（残った「_」は、保存のときに数えて知らせる）。
    列名を一つだけ渡す。タイトルの文の中に列名を入れるときは、列名の部分だけを渡す
    （f"{fk.column_label(列名)}別の転出率"）。文を丸ごと渡すと、文のどこまでが列名かが分からない。
    """
    parts = column.split("_")
    if len(parts) < 2 or not all(parts):
        return column
    return f"{parts[0]}（{'・'.join(parts[1:])}）"


def money_unit(max_value: float) -> tuple[float, str]:
    """金額の単位を、その図の最大値で決める。返すのは（割る数、単位の名前）。"""
    if abs(max_value) < 1e4:
        return 1.0, "円"
    if abs(max_value) < 1e8:
        return 1e4, "万円"
    return 1e8, "億円"


def _read_csv_or_explain(csv_path: str, **kwargs: Any) -> Any:
    """CSV を読む。読めないときは、エラーの種類の名前だけを書いた ValueError を出す。"""
    import pandas as pd

    try:
        return pd.read_csv(csv_path, encoding="utf-8-sig", **kwargs)
    except (OSError, ValueError) as error:
        # pandas や文字コードのエラーの文には、ファイルの中身の一部が入ることがあるので、種類だけを出す。
        raise ValueError(
            f"{csv_path} を読めませんでした（{type(error).__name__}）。"
            "分析の表のパスと、文字コード（UTF-8）を確かめてください。"
        ) from None


def category_colors(csv_path: str, column: str) -> dict[Any, str]:
    """区分と色の対応を、分析の表でその列の値が最初に現れる順で決める。

    読むのは、見出しの行と、指定した 1 列だけである。値は、標準出力にもファイルにも出さない。
    区分が 10 個を超えると、11 個目から、同じ色を繰り返す。
    """
    if column not in _read_csv_or_explain(csv_path, nrows=0).columns:
        raise ValueError(
            f"列「{column}」が {csv_path} にありません。分析の表の列名を確かめてください。"
        )
    values = _read_csv_or_explain(csv_path, usecols=[column])[column]
    seen = list(dict.fromkeys(values.dropna()))
    return {v: TAB10[i % len(TAB10)] for i, v in enumerate(seen)}


def _width_units(s: str) -> float:
    return sum(
        1.0 if unicodedata.east_asian_width(c) in ("W", "F", "A") else 0.55 for c in s
    )


def _wrap_note(s: str, max_units: float) -> str:
    lines, cur, w = [], "", 0.0
    for ch in s:
        cw = _width_units(ch)
        if w + cw > max_units and cur:
            lines.append(cur)
            cur, w = "", 0.0
        cur += ch
        w += cw
    if cur:
        lines.append(cur)
    return "\n".join(lines)


def _data_axes(fig: Figure) -> list[Axes]:
    return [a for a in fig.axes if a.get_label() != "<colorbar>" and a.get_visible()]


def _panels(axes: list[Axes]) -> list[list[Axes]]:
    """同じ枠に重ねた軸（主軸と、twinx で作った右の軸）を、1 個のパネルにまとめる。"""
    groups: dict[tuple[float, ...], list[Axes]] = {}
    for ax in axes:
        key = tuple(round(v, 4) for v in ax.get_position().bounds)
        groups.setdefault(key, []).append(ax)
    return list(groups.values())


def _axis_is_drawn(ax: Axes, axis: Any) -> bool:
    """軸が図に描かれるか。ax.axis("off") や axis.set_visible(False) で消した軸は、描かれない。"""
    return ax.get_visible() and ax.axison and axis.get_visible()


def _legend_spec(lg: Legend) -> LegendSpec:
    """凡例から、(印, 名前, 見出し) を取り出す。"""
    labels = [t.get_text() for t in lg.get_texts()]
    return list(lg.legend_handles), labels, lg.get_title().get_text() or None


def _remove_axes_legends(axes: list[Axes]) -> None:
    for ax in axes:
        lg = ax.get_legend()
        if lg is not None:
            lg.remove()


def _requested_legend(axes: list[Axes], req: dict[str, Any]) -> LegendSpec:
    """fk.legend() で頼まれた凡例の中身。印を渡されていなければ、全パネルの系列を集める。"""
    handles, labels = req["handles"], req["labels"]
    if handles is None:
        handles, labels = [], []
        for ax in axes:
            for handle, label in zip(*ax.get_legend_handles_labels()):
                if label not in labels:
                    handles.append(handle)
                    labels.append(label)
    return handles, labels, req["title"]


def _panel_series(group: list[Axes]) -> tuple[list[Artist], list[str]]:
    """1 個のパネルの凡例に載っている系列。主軸と右の軸の凡例は、続けて 1 個に数える。"""
    handles: list[Artist] = []
    labels: list[str] = []
    for ax in group:
        lg = ax.get_legend()
        if lg is not None:
            handles += lg.legend_handles
            labels += [t.get_text() for t in lg.get_texts()]
    return handles, labels


def _collect_legend(fig: Figure, report: Report) -> LegendSpec | None:
    """図の下に置く凡例の中身を集める。パネルごとに系列が違うときは None を返す。

    左右に縦軸がある図で、主軸と右の軸のそれぞれに凡例があるときは、1 個にまとめる。
    凡例の見出しは、集めた凡例の見出しがすべて同じときだけ残す。
    """
    axes = _data_axes(fig)
    req = fig._fk["legend"]
    if req is not None:
        spec = _requested_legend(axes, req)
        _remove_axes_legends(axes)
        for lg in list(fig.legends):  # fig.legend() の凡例が別にあれば、二重にしない
            lg.remove()
        return spec
    if fig.legends:  # プログラムが fig.legend() で作った、図全体の凡例
        spec = _legend_spec(fig.legends[0])
        for lg in list(fig.legends):
            lg.remove()
        report["fixed"].append(_MOVED_LEGEND)
        return spec
    legends = [ax.get_legend() for ax in axes if ax.get_legend() is not None]
    if not legends:
        return None
    series = [s for s in map(_panel_series, _panels(axes)) if s[1]]
    if len({tuple(labels) for _, labels in series}) > 1:
        # パネルごとに系列が違う。位置は _check_legend_and_ylabel が確かめる
        return None
    handles, labels = series[0] if series else ([], [])
    titles = {lg.get_title().get_text() for lg in legends}
    _remove_axes_legends(axes)
    report["fixed"].append(_MOVED_LEGEND)
    if len(titles) > 1:
        report["fixed"].append(_DROPPED_LEGEND_TITLE)
        return handles, labels, None
    return handles, labels, titles.pop() or None


def _check_panels(fig: Figure, axes: list[Axes], report: Report) -> None:
    cols = 1
    for ax in axes:
        ss = ax.get_subplotspec()
        if ss is not None:
            cols = max(cols, ss.get_gridspec().ncols)
    if cols > MAX_COLS:
        report["check"].append(
            f"パネルが横に {cols} 個並んでいます。横に並べるのは {MAX_COLS} 個までです"
        )
    if len(axes) < 2:
        return
    fw_in, fh_in = fig.get_size_inches()
    hs = [ax.get_position().height * fh_in for ax in axes]
    ws = [ax.get_position().width * fw_in for ax in axes]
    if min(hs) < SMALL_PANEL_H or min(ws) < SMALL_PANEL_W:
        report["check"].append(
            f"パネルが {len(axes)} 個あり、いちばん小さい枠は 横 {min(ws):.1f} × 縦 {min(hs):.1f} インチです。"
            "図を見て読みにくいときは、形を変えてください（図を分ける、区分を行に並べた 1 枚にする、載せるものを絞って残りは表にする、など）"
        )


def _check_title(fig: Figure, axes: list[Axes], report: Report) -> None:
    suptitle = getattr(fig, "_suptitle", None)
    has_title = bool(suptitle is not None and suptitle.get_text().strip()) or any(
        ax.get_title().strip() or ax.get_title(loc="left").strip() for ax in axes
    )
    if not has_title:
        report["check"].append(
            "図にタイトルがありません（決まり：図には、何を示す図かを、タイトルに書く）"
        )


def _check_axis(axis: Any, name: str, tag: str, renderer: Any, report: Report) -> None:
    labs = [t for t in axis.get_ticklabels() if t.get_visible() and t.get_text()]
    if any(abs(t.get_rotation()) % 180 > 1 for t in labs):
        report["check"].append(
            f"{tag}{name}の目盛ラベルが傾いています（決まり：目盛ラベルは傾けない。入らないときは、横棒にするか、ラベルを折り返す）"
        )
    boxes = [t.get_window_extent(renderer) for t in labs]
    if any(boxes[k].overlaps(boxes[k + 1]) for k in range(len(boxes) - 1)):
        report["check"].append(f"{tag}{name}の目盛ラベルが重なっています")
    numeric = all(_is_number(t.get_text()) for t in labs) if labs else False
    title = axis.get_label().get_text().replace("\n", "")
    if numeric and not title:
        report["check"].append(
            f"{tag}{name}は数字の軸ですが、軸のタイトルがありません（決まり：量を表す軸には、何の量かと単位を書く）"
        )
    lo, hi = sorted(axis.get_view_interval())
    if (
        numeric
        and hi <= 1.0001
        and lo >= -0.0001
        and any(k in title for k in ("率", "割合", "%", "％"))
    ):
        report["check"].append(
            f"{tag}{name}の割合が 0〜1 のままです（決まり：割合は、0〜100 の % に直してから描く）"
        )


def _check_bars(ax: Axes, tag: str, report: Report) -> None:
    """棒（ax.bar、ax.barh、ax.hist で描いたもの）の、量を表す軸が 0 を含むかを確かめる。

    帯（axvspan）や箱のような、棒でない図形は見ない。棒の向きは、matplotlib が覚えている。
    """
    for bars in ax.containers:
        if not isinstance(bars, BarContainer) or bars.orientation is None:
            continue
        axis = ax.xaxis if bars.orientation == "horizontal" else ax.yaxis
        lo, hi = sorted(axis.get_view_interval())
        if lo > 0 or hi < 0:
            report["check"].append(
                f"{tag}棒の図の、量を表す軸が 0 から始まっていません（決まり：棒の原点は 0）"
            )
            return


def _overlap(a: Any, b: Any) -> bool:
    """二つの枠が、縦にも横にも、2 画素を超えて重なっているか。"""
    across = min(a.x1, b.x1) - max(a.x0, b.x0)
    down = min(a.y1, b.y1) - max(a.y0, b.y0)
    return across > 2 and down > 2


def _check_legend_and_ylabel(ax: Axes, tag: str, renderer: Any, report: Report) -> None:
    frame = ax.get_window_extent(renderer)
    lg = ax.get_legend()
    if lg is not None and _overlap(lg.get_window_extent(renderer), frame):
        report["check"].append(
            f"{tag}凡例がグラフの枠の内側にあります（決まり：凡例は、グラフの枠の外に置く。パネルごとに系列が違うときは、それぞれのパネルの右の外に置く）"
        )
    yl = ax.yaxis.get_label()
    if yl.get_text() and yl.get_window_extent(renderer).height > frame.height * 1.02:
        report["check"].append(
            f"{tag}縦軸のタイトルが、グラフの枠の高さより長くなっています。タイトルを短くすると収まります"
        )


def _check_legend_overlap(
    fig: Figure, axes: list[Axes], renderer: Any, report: Report
) -> None:
    """軸に残した凡例が、ほかの凡例や、軸の目盛ラベルと軸のタイトルに重なっていないかを確かめる。"""
    legends = [ax.get_legend() for ax in axes if ax.get_legend() is not None]
    if not legends:
        return
    hidden = _texts_not_drawn(fig)
    axis_texts = [
        t
        for ax in axes
        for axis in (ax.xaxis, ax.yaxis)
        for t in (*axis.get_ticklabels(), axis.get_label())
        if id(t) not in hidden and t.get_visible() and t.get_text().strip()
    ]
    # 凡例を先に並べる。凡例ごとに、そのあとに並ぶ凡例と、軸の文字のすべてを相手に確かめる
    boxes = [item.get_window_extent(renderer) for item in (*legends, *axis_texts)]
    if any(_overlap(boxes[k], b) for k in range(len(legends)) for b in boxes[k + 1 :]):
        report["check"].append(
            "凡例が、ほかの凡例か、軸の目盛ラベルや軸のタイトルに重なっています。"
            "図を開いて確かめ、凡例の位置をずらしてください"
        )


def _texts_not_drawn(fig: Figure) -> set[int]:
    """図に描かれない文字を返す。はみ出しの確かめから外す。

    消した軸の目盛ラベルと軸のタイトル、軸の範囲の外にある目盛のラベル、見えない枠の中の文字。
    """
    hidden: set[int] = set()
    for ax in fig.axes:
        if not ax.get_visible():
            hidden.update(id(t) for t in ax.findobj(matplotlib.text.Text))
            continue
        for axis in (ax.xaxis, ax.yaxis):
            ticks = list(axis.get_major_ticks()) + list(axis.get_minor_ticks())
            if not _axis_is_drawn(ax, axis):
                hidden.update(
                    id(t) for tick in ticks for t in (tick.label1, tick.label2)
                )
                hidden.update((id(axis.get_label()), id(axis.get_offset_text())))
                continue
            lo, hi = sorted(axis.get_view_interval())
            pad = (hi - lo) * 1e-6
            for tick in ticks:
                if not (lo - pad <= tick.get_loc() <= hi + pad):
                    hidden.update((id(tick.label1), id(tick.label2)))
    return hidden


def _check_overflow(fig: Figure, renderer: Any, report: Report) -> None:
    """文字が図からはみ出しているかを確かめる。文字の中身は出さない（データの値が入ることがある）。"""
    fig_w, fig_h = fig.get_size_inches() * fig.dpi
    hidden = _texts_not_drawn(fig)
    left = right = top = bottom = False
    for t in fig.findobj(matplotlib.text.Text):
        if id(t) in hidden or not t.get_visible() or not t.get_text().strip():
            continue
        bb = t.get_window_extent(renderer)
        left = left or bb.x0 < -1
        right = right or bb.x1 > fig_w + 1
        top = top or bb.y1 > fig_h + 1
        bottom = bottom or bb.y0 < -1
    found = (("左", left), ("右", right), ("上", top), ("下", bottom))
    sides = "と".join(name for name, out in found if out)
    if sides:
        report["check"].append(
            f"文字が、図の{sides}の端からはみ出しています。図を開いて、どの文字かを確かめてください"
        )


def _check_axes(ax: Axes, tag: str, renderer: Any, report: Report) -> None:
    """1 個の軸の組（横軸と縦軸）を確かめる。消した軸と、円形の軸（レーダーチャート）は見ない。"""
    if ax.name != "rectilinear":
        return
    on_top = ax.xaxis.get_label_position() == "top"
    on_right = ax.yaxis.get_label_position() == "right"
    names = (
        (ax.xaxis, "上の横軸" if on_top else "横軸"),
        (ax.yaxis, "右の縦軸" if on_right else "縦軸"),
    )
    for axis, name in names:
        if _axis_is_drawn(ax, axis):
            _check_axis(axis, name, tag, renderer, report)


def _check_underscores(fig: Figure, report: Report) -> None:
    """図の文字（タイトル、凡例、目盛、注記など）に残った「_」を数えて知らせる。

    数式の中の「_」は数えない。文字の中身は出さない（データの値が入ることがある）。
    """
    left = [
        t
        for t in fig.findobj(Text)
        if t.get_visible() and "_" in _outside_math(t.get_text())
    ]
    if left:
        report["check"].append(
            f"図の文字（タイトル、凡例、目盛、注記など）に「_」が残っています（{len(left)} か所）。"
            "列名から作った文字であれば、fk.column_label() を通して書いてください。"
            "区分の値など、データの中の値であれば、そのままでかまいません"
        )


def _checks(fig: Figure, report: Report) -> None:
    """保存の前に、機械で分かることを確かめて、report["check"] に足す。"""
    axes = _data_axes(fig)
    panels = _panels(axes)
    _check_panels(fig, [group[0] for group in panels], report)
    _check_title(fig, axes, report)
    renderer = fig.canvas.get_renderer()
    for i, group in enumerate(panels, 1):
        tag = f"パネル {i}：" if len(panels) > 1 else ""
        for ax in group:
            _check_axes(ax, tag, renderer, report)
            _check_bars(ax, tag, report)
            _check_legend_and_ylabel(ax, tag, renderer, report)
    _check_legend_overlap(fig, axes, renderer, report)
    _check_overflow(fig, renderer, report)
    _check_underscores(fig, report)
    report["check"] = list(dict.fromkeys(report["check"]))  # 同じ知らせは、1 回だけ出す


def _is_number(s: str) -> bool:
    s = s.replace(",", "").replace("%", "").replace("−", "-").replace("+", "").strip()
    try:
        float(s)
        return True
    except ValueError:
        return False


def _adopt(fig: Figure, report: Report) -> None:
    """fk.new_figure で始めていない図に、共通の設定と、決まった幅を入れる。"""
    _apply_style()
    w0, h0 = fig.get_size_inches()
    base_h = min(h0 * WIDTH / w0 if w0 > WIDTH * 1.05 else h0, MAX_HEIGHT_LABELS)
    fig._fk = {"notes": [], "legend": None, "base_h": base_h}
    fig.set_size_inches(WIDTH, base_h)
    fig.set_layout_engine("constrained")
    report["check"].append(
        "この図は fk.new_figure で始めていません。共通の設定（文字の大きさ、軸線、色）が入っていないことがあります"
    )


def _outside_math(text: str) -> str:
    """matplotlib が数式として描く部分（「$」で挟んだ部分）を除いた文字を返す。

    matplotlib は、印の「$」（「\\$」は印にならない）が 2 個以上の偶数個あるときにだけ、数式として描く。
    """
    marks = [match.start() for match in re.finditer(r"(?<!\\)\$", text)]
    if len(marks) < 2 or len(marks) % 2:
        return text
    pieces = []
    last = 0
    for start, end in zip(marks[::2], marks[1::2], strict=True):
        pieces.append(text[last:start])
        last = end + 1
    pieces.append(text[last:])
    return "".join(pieces)


def _make_ylabels_vertical(axes: list[Axes], report: Report) -> None:
    for ax in axes:
        yl = ax.yaxis.get_label()
        txt = yl.get_text()
        if txt and "\n" not in txt and abs(yl.get_rotation() - 90) < 1:
            ax.set_ylabel(
                vertical(txt),
                rotation=0,
                ha="left" if ax.yaxis.get_label_position() == "right" else "right",
                va="center",
                multialignment="center",
                linespacing=1.05,
            )
            if "縦軸のタイトルを縦書きにしました" not in report["fixed"]:
                report["fixed"].append("縦軸のタイトルを縦書きにしました")


def _place_legend(
    fig: Figure, lg_spec: LegendSpec, x0: float, x1: float, y: float
) -> Legend:
    """凡例を、グラフの枠の下の中央に置く。幅に収まるまで、列の数を減らす。"""
    handles, labels, title = lg_spec
    limit_in = max((x1 - x0) * WIDTH, WIDTH - 2 * _MARGIN_IN)
    ncol = len(labels)
    while True:
        leg = fig.legend(
            handles,
            labels,
            title=title,
            loc="upper center",
            bbox_to_anchor=((x0 + x1) / 2, y),
            ncol=ncol,
            frameon=False,
            handlelength=1.6,
            columnspacing=1.6,
            borderaxespad=0,
        )
        leg.set_in_layout(False)
        fig.canvas.draw()
        if leg.get_window_extent().width / fig.dpi <= limit_in or ncol == 1:
            return leg
        leg.remove()
        ncol -= 1


def _place_below(
    fig: Figure,
    axes: list[Axes],
    lg_spec: LegendSpec | None,
    strip_in: float,
) -> float:
    """凡例と注記を、グラフの枠の下の帯（高さ strip_in インチ）に置き、使った高さを返す。"""
    st = fig._fk
    for art in st.get("_arts", []):
        art.remove()
    st["_arts"] = []
    total = min(st["base_h"] + strip_in, MAX_TOTAL_HEIGHT)
    fig.set_size_inches(WIDTH, total)
    fig.get_layout_engine().set(
        rect=(0, strip_in / total, 1, (total - strip_in) / total)
    )
    fig.canvas.draw()
    pos = [a.get_position() for a in axes]
    x0, x1 = min(p.x0 for p in pos), max(p.x1 for p in pos)
    y = strip_in / total - _GAP_IN / total
    used = _GAP_IN
    if lg_spec is not None:
        leg = _place_legend(fig, lg_spec, x0, x1, y)
        st["_arts"].append(leg)
        h_in = leg.get_window_extent().height / fig.dpi
        used += h_in + _GAP_IN
        y -= (h_in + _GAP_IN) / total
    if st["notes"]:
        max_units = (WIDTH - 2 * _MARGIN_IN) * 72 / _NOTE_PT
        text = "\n".join(_wrap_note(n, max_units) for n in st["notes"])
        t = fig.text(
            _MARGIN_IN / WIDTH,
            y,
            text,
            ha="left",
            va="top",
            fontsize=_NOTE_PT,
            linespacing=1.4,
        )
        t.set_in_layout(False)
        fig.canvas.draw()
        st["_arts"].append(t)
        used += t.get_window_extent().height / fig.dpi + _GAP_IN
    return used


def _print_report(fig: Figure, name: str, report: Report) -> None:
    w, h = fig.get_size_inches()
    print(f"【図の確かめ】figures/{name}.png（{w:.1f} × {h:.1f} インチ、300dpi）")
    if report["fixed"]:
        print("  道具が直したこと：" + "／".join(report["fixed"]))
    if report["check"]:
        print("  確かめてほしいこと：")
        for c in report["check"]:
            print("   ・" + c)
    else:
        print("  確かめてほしいこと：なし")


def _finish(fig: Figure) -> Report:
    """仕上げ（縦軸のタイトル、凡例と注記の位置）をして、確かめの結果を返す。"""
    report: Report = {"fixed": [], "check": []}
    if not hasattr(fig, "_fk"):
        _adopt(fig, report)
    if fig.get_layout_engine() is None:
        fig.set_layout_engine("constrained")
    axes = _data_axes(fig)
    _make_ylabels_vertical(axes, report)
    lg_spec = _collect_legend(fig, report)
    if lg_spec is not None and not lg_spec[1]:
        lg_spec = None
    fig.canvas.draw()
    if axes and (lg_spec is not None or fig._fk["notes"]):
        need = _place_below(fig, axes, lg_spec, 0.6)
        _place_below(fig, axes, lg_spec, need)
        if fig._fk["base_h"] + need > MAX_TOTAL_HEIGHT + 0.01:
            below = "と".join(
                word
                for word, placed in (("凡例", lg_spec), ("注記", fig._fk["notes"]))
                if placed
            )
            report["fixed"].append(
                f"{below}を入れると、図の高さが上限（{MAX_TOTAL_HEIGHT} インチ）を超えるので、"
                "グラフの部分を縮めました"
            )
    fig.canvas.draw()
    _checks(fig, report)
    return report


# Windows が予約している名前。ファイルの名前に使えない
_RESERVED_NAME = re.compile(r"(?i)CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]")


def save(fig: Figure, output_dir: str, name: str) -> str:
    """仕上げをして、確かめて、<output_dir>/figures/<name>.png に保存する。

    name は、ファイルの名前だけにする（文字、数字、「_」「-」。拡張子と、フォルダの区切りは入れられない）。保存できても、
    できなくても、図を閉じる。
    """
    try:
        if not re.fullmatch(r"[\w\-]+", name) or _RESERVED_NAME.fullmatch(name):
            raise ValueError(
                "name には、ファイルの名前だけを渡してください（使える文字は、文字、数字、「_」「-」。"
                "拡張子と、フォルダの区切りは入れられません。ほかの文字は「_」に置き換えてください。"
                "CON、NUL など、Windows が予約している名前も使えません）。"
            )
        report = _finish(fig)
        out_dir = os.path.join(output_dir, "figures")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"{name}.png")
        fig.savefig(path, dpi=300)
        _print_report(fig, name, report)
        return path
    finally:
        plt.close(fig)
