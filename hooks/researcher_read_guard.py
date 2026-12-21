#!/usr/bin/env python3
"""PreToolUse フック — 表に載った役が Read で開けるファイルを、役ごとの許可リストに絞る関門。

なぜ要るか:
    分析層の researcher は、ウェブ検索・ウェブ取得と Read の両方を持つ唯一の役である。
    そのため、外から取ってきた文章に仕込まれた指示に従って生データのファイルを開き、
    検索語などに混ぜて外へ送る、という経路が、道具の上では残っている。この関門は、
    その経路を閉じるためにある。役ごとの決まりは ALLOWED_FILE_NAMES_BY_ROLE の表に
    一つにまとめてある（いま載っているのは researcher だけ）。

どこで効くか:
    登録場所は `.claude/settings.json`（分析層）の hooks（PreToolUse / matcher は Read）
    であり、分析層のすべての Read で起動する（main セッションの PM の Read も含む）。
    絞り込みの判定をするのは、イベントの `agent_type` が表に載った役のときだけで、
    それ以外（`agent_type` が無い main セッション、表に無い役）は通す。
    役の定義の frontmatter ではなく settings.json に置くのは、frontmatter のフックが、
    フォルダそのものを信頼していないとき（親フォルダだけを信頼している場合や、
    `claude -p`・SDK で信頼していないフォルダを動かした場合）には使われないためである。
    settings.json のフックは、どちらの場合も使われる。

    登録されている命令は次のとおりである。末尾の `|| { ...; exit 2; }` は、このスクリプトが
    起動する前に失敗した場合（`tools/run` が Python を見つけられない等）も止める側に倒す
    ためのもので、そのときは役を問わずすべての Read が止まる。原因と、README の Python と uv を
    準備する手順を見るよう促す文言を、標準エラーに書く（文言は settings.json にある）。
    README は節の名前や番号では指さない。README の構成が変わっても文言が古びないためである。

        bash "$CLAUDE_PROJECT_DIR/tools/run" \\
            "$CLAUDE_PROJECT_DIR/hooks/researcher_read_guard.py" \\
            || { echo '...' >&2; exit 2; }

何をするか:
    標準入力から PreToolUse のイベント（JSON）を受け取り、まず `agent_type` で判定の
    要否を決める。要るときだけ、`tool_input.file_path` を `pathlib.Path.resolve()` で
    解決する（`..` とシンボリックリンクを解いて実体のパスにする）。判定は必ず解決後の
    パスに対して行う。解決後のパスのファイル名が、その役の許可リストのいずれかと完全に
    一致し、かつ解決後のパスが実在するファイルであれば通す。それ以外はすべて止める。
    相対パスは、このフックのプロセスの作業ディレクトリに対して解決される。分析層は
    ファイルの場所を絶対パスで渡す決まりなので（`CLAUDE.md` → 動かすときの約束）、
    相対パスは通常は来ない。判定が要らない Read を速く返すため、パスの解決などの重い
    処理は、判定が要ると決まってから行う。

    名前の照合を抜ける道が二つあるので、それぞれ別に塞ぐ。
    一つはハードリンク。`resolve()` はシンボリックリンクを追えるが、ハードリンクは同じ実体を
    指す対等な別名なので追いようがなく、生データに許可された名前のリンクを張れば名前も実在も
    一致してしまう。そこで名前と実在を確かめた後に、リンク数（`st_nlink`）が 1 より大きければ
    止める。普通に作られたファイルのリンク数は Windows・macOS・Linux いずれでも 1 である。
    もう一つはネットワークのパス（UNC）。区切りが 2 つ続くパスは、解決しようとした時点で
    相手のホストへ接続・認証を試み、この機械の資格情報を晒しうる。だから UNC は
    `resolve()` も `is_file()` も呼ばずに、渡された文字列の先頭 2 文字だけを見て止める。

終了番号:
    0 = 通す。2 = 止める（理由は標準エラーへ）。Claude Code は 2 以外の失敗では
    ツール呼び出しを止めないので、2 以外は返さない。

想定外の失敗も、すべて止める側に倒す:
    イベントそのものが読めないとき（標準入力が空、JSON が壊れている、JSON のオブジェクト
    でない）は、誰の Read か分からないので止める。`agent_type` が文字列でないときも、
    誰の Read か確かめられないので止める。表に載った役については、`tool_input` が辞書で
    ない、`file_path` が無い、パスの解決が例外を投げる——そうしたあらゆる例外で、通さずに
    止める。理由はこうである。このスクリプトは経路を閉じるための関門であり、通すか止めるか
    分からないときに通すと、関門の意味が無くなる。表に無い役の Read は `tool_input` を
    見ずに通す（その役に、余計な理由で止まる面を作らない）。

標準入力は UTF-8 として読む:
    案件フォルダの名前には日本語が入りうるので、既定ロケール（Windows では cp932）での
    復号に依存すると、通すべきファイルのパスが化けて止められてしまう。符号化は環境変数の
    設定ではなく、このスクリプト自身で固定する。

漏れの防止:
    標準エラーには、パスと止めた理由だけを書く。受け取ったイベントの中身そのもの
    （JSON 全体など）は書き出さない。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

#: 役ごとの、Read で開いてよいファイル名の表。キーは PreToolUse イベントの
#: `agent_type`（役の名前）。ファイル名の完全一致で照合する（置き場は案件によって
#: 変わるため、ディレクトリでは縛らない）。表に無い役の Read は判定せずに通す。
ALLOWED_FILE_NAMES_BY_ROLE: dict[str, tuple[str, ...]] = {
    "researcher": (
        "requirements_summary.json",
        "data_audit.json",
        "research-output.json",
    ),
}

#: パスの区切り文字。Windows は両方を区切りとして扱うので、どちらも同じに見る。
PATH_SEPARATORS = ("\\", "/")

#: 終了番号。0 以外は 2 だけを使う（Claude Code が Read を止めるのは 2 のときだけ）。
EXIT_ALLOW = 0
EXIT_BLOCK = 2

#: 止める理由の文言。ここに集めておけば、役に届く言葉を一望して直せる。
REASON_NETWORK_PATH = (
    "ネットワークのパス（UNC）は受け付けません。判定の前にネットワークへ接続を試みること"
    "になり、この機械の資格情報を外へ晒すおそれがあるためです。場所は `C:/...` のような"
    "ローカルの絶対パスで渡してください。"
)
REASON_NAME_MISMATCH = (
    "解決後のファイル名 '{name}' が、開いてよい {count} つの名前のどれとも一致しません。"
)
REASON_NOT_A_FILE = (
    "名前は開いてよい {count} つに含まれますが、解決後のパスに実在するファイルがありません"
    "（ディレクトリの場合、まだ作られていない場合も同じです）。"
)
REASON_HARD_LINK = (
    "このファイルには別の名前（ハードリンク）が張られています。中身が、名前から想像される"
    "ものと違うおそれがあるため通しません。"
)
REASON_AGENT_TYPE_NOT_STR = (
    "PreToolUse イベントを確かめられませんでした"
    "（agent_type が文字列ではなく、誰の Read か確かめられません）。"
)


def _unverifiable(detail: str) -> str:
    """「イベントを確かめられなかった」系の理由を組み立てる。

    Args:
        detail: 確かめられなかった事情。例外の型の名前など、パス以外の値を含めない。

    Returns:
        止める理由の文言。
    """
    return f"PreToolUse イベントを確かめられませんでした（{detail}）。"


class _EventUnverifiable(Exception):
    """PreToolUse イベントを確かめられなかったことを表す（止める側に倒す）。

    型が違う・項目が無い・JSON として読めない——原因はいろいろだが、この関門にとっては
    どれも同じ一つのことである。「イベントを確かめられない」。だから例外も一つにする。
    """


def _force_utf8_stderr() -> None:
    """標準エラーの符号化を UTF-8 に固定する。

    止める理由は日本語で書くため、受け手の既定の符号化（Windows では cp932）に依存すると
    文字によっては書き出しに失敗する。失敗しても止める判断は変えないので、例外は握って進む。
    """
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        pass


def _read_stdin_as_utf8() -> str:
    """標準入力を UTF-8 として読んで返す。

    案件フォルダの名前には日本語が入りうる。既定ロケール（Windows では cp932）で復号すると、
    通すべきファイルのパスが化けて止められてしまうので、符号化はここで固定する。復号できない
    並びは置換文字にする——化けたパスは名前も実在も一致しなくなり、止める側に倒れる。

    Returns:
        標準入力の本文。`sys.stdin.buffer` が無い環境では、テキストのまま読んだ本文。
    """
    buffer = getattr(sys.stdin, "buffer", None)
    if buffer is None:
        # 標準入力が差し替えられていて生のバイト列が取れない場合。符号化は選べないが、
        # 読めるものは読む（読めなければ呼び出し側の例外処理が止める側に倒す）。
        return sys.stdin.read()
    return buffer.read().decode("utf-8", errors="replace")


def _is_network_path(path_text: str) -> bool:
    """渡されたパスがネットワークのパス（UNC 形式）かどうかを返す。

    区切りが 2 つ続く形は、Windows ではすべて UNC として扱われる（`//host/share` の
    ように前向きの斜線で書いても同じ）。判定は解決の前に、渡された文字列のまま行う——
    解決してから気づいても、そのときにはもう接続を試みている。

    Args:
        path_text: イベントで渡されたパスの文字列。

    Returns:
        先頭 2 文字がどちらも区切りなら True。
    """
    return (
        len(path_text) >= 2
        and path_text[0] in PATH_SEPARATORS
        and path_text[1] in PATH_SEPARATORS
    )


def _block(
    reason: str,
    role: str | None = None,
    allowed: tuple[str, ...] = (),
    given_path: str | None = None,
    resolved_path: str | None = None,
) -> int:
    """止めた理由を標準エラーに書き、終了番号 2 を返す。

    Args:
        reason: なぜ止めたか。名前が合わない／実在しない／イベントを確かめられない、の
            区別がつく文言を渡す。
        role: 止めた Read の役の名前。誰の Read か分からないときは None（そのときは
            許可リストの案内を書かない）。
        allowed: その役が開いてよいファイル名。
        given_path: イベントで渡されたパス。分からないときは None。
        resolved_path: 解決後のパス。渡されたパスと同じ、または解決できなかったときは None。

    Returns:
        終了番号 2。
    """
    lines = ["researcher_read_guard フックが Read を止めました。"]
    if given_path is not None:
        lines.append(f"止めた対象（渡されたパス）: {given_path}")
        if resolved_path is not None and resolved_path != given_path:
            lines.append(f"解決後のパス: {resolved_path}")
    lines.append(f"理由: {reason}")
    if role is not None:
        lines.append(
            f"{role} が Read で開けるのは、次の {len(allowed)} つだけです: "
            f"{'、'.join(allowed)}。"
        )
    lines.append(
        "必要なファイルが開けないときは、読もうとしたことと、止められた理由を報告に"
        "添えて返してください。"
    )
    sys.stderr.write("\n".join(lines) + "\n")
    return EXIT_BLOCK


def _parse_event(raw: str) -> dict:
    """標準入力の本文を、PreToolUse イベント（JSON のオブジェクト）として解釈する。

    Args:
        raw: 標準入力から読んだイベントの本文。

    Returns:
        解釈したイベント。

    Raises:
        _EventUnverifiable: イベントとして読めないとき。文言には、イベントの中身
            そのものを含めない。
    """
    if not raw.strip():
        raise _EventUnverifiable(_unverifiable("標準入力が空です"))
    try:
        event = json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        raise _EventUnverifiable(
            _unverifiable("標準入力を JSON として解釈できません")
        ) from None
    if not isinstance(event, dict):
        raise _EventUnverifiable(
            _unverifiable("イベントが JSON のオブジェクトではありません")
        )
    return event


def _extract_file_path(event: dict) -> str:
    """PreToolUse イベントから `tool_input.file_path` を取り出す。

    Args:
        event: 解釈済みのイベント。

    Returns:
        取り出した file_path の文字列。

    Raises:
        _EventUnverifiable: `tool_input` が辞書でない、または `file_path` に空でない
            文字列が入っていないとき。
    """
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        raise _EventUnverifiable(
            _unverifiable("tool_input が JSON のオブジェクトではありません")
        )
    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not file_path:
        raise _EventUnverifiable(
            _unverifiable("tool_input.file_path に文字列のパスが入っていません")
        )
    return file_path


def _judge_path(given_path: str, role: str, allowed: tuple[str, ...]) -> int:
    """表に載った役の Read について、渡されたパスを許可リストで判定する。

    Args:
        given_path: イベントで渡されたパス。
        role: 役の名前（止める文言に使う）。
        allowed: その役が開いてよいファイル名。

    Returns:
        終了番号（0 = 通す / 2 = 止める）。
    """
    rule = {"role": role, "allowed": allowed}
    count = len(allowed)

    # 解決の前に見る。解決してからでは、その時点でもう相手のホストへ出てしまう。
    if _is_network_path(given_path):
        return _block(REASON_NETWORK_PATH, given_path=given_path, **rule)

    try:
        resolved = Path(given_path).resolve()
    except (OSError, ValueError, RuntimeError) as exc:
        return _block(
            _unverifiable(f"パスを解決できません: {type(exc).__name__}"),
            given_path=given_path,
            **rule,
        )

    # ここから先の理由は、渡されたパスと解決後のパスの両方を見せる。
    at = {"given_path": given_path, "resolved_path": str(resolved), **rule}

    if resolved.name not in allowed:
        return _block(
            REASON_NAME_MISMATCH.format(name=resolved.name, count=count), **at
        )

    try:
        if not resolved.is_file():
            return _block(REASON_NOT_A_FILE.format(count=count), **at)
    except OSError as exc:
        return _block(
            _unverifiable(f"パスの実在を確かめられません: {type(exc).__name__}"), **at
        )

    # ここまでで名前と実在は確かめた。残るのはハードリンク——同じ実体に別の名前を張る手で、
    # `resolve()` では見抜けない。リンク数で見る（follow_symlinks=False で、解決後のパス
    # そのものの数を読む）。
    try:
        link_count = os.stat(resolved, follow_symlinks=False).st_nlink
    except OSError as exc:
        return _block(
            _unverifiable(f"ファイルの情報を読めません: {type(exc).__name__}"), **at
        )

    if link_count > 1:
        return _block(REASON_HARD_LINK, **at)

    return EXIT_ALLOW


def main() -> int:
    """標準入力のイベントを判定し、終了番号（0 = 通す / 2 = 止める）を返す。

    判定の順序:
        1. イベントが読めない → 止める（誰の Read か分からない）。
        2. `agent_type` が無い・null → 通す（main セッションの Read）。
        3. `agent_type` が文字列でない → 止める（誰の Read か確かめられない）。
        4. `agent_type` が表に無い → 通す。
        5. 表にある → その役の許可リストで、パスを判定する。
    """
    raw = _read_stdin_as_utf8()

    try:
        event = _parse_event(raw)
    except _EventUnverifiable as exc:
        return _block(str(exc))

    role = event.get("agent_type")
    if role is None:
        return EXIT_ALLOW
    if not isinstance(role, str):
        return _block(REASON_AGENT_TYPE_NOT_STR)

    allowed = ALLOWED_FILE_NAMES_BY_ROLE.get(role)
    if allowed is None:
        return EXIT_ALLOW

    try:
        given_path = _extract_file_path(event)
    except _EventUnverifiable as exc:
        return _block(str(exc), role=role, allowed=allowed)

    return _judge_path(given_path, role, allowed)


if __name__ == "__main__":
    # 符号化の固定は try の外で先に済ませる。こうすれば、下の except から呼ぶ _block() も
    # UTF-8 で書き出せる（_force_utf8_stderr 自身は例外を握るので、ここでは投げない）。
    _force_utf8_stderr()
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 — 想定外の例外も止める側に倒す。
        # 文言は _block() に一本化する。ここで書き直すと、直すときに片方だけ直って食い違う。
        sys.exit(
            _block(
                "PreToolUse イベントを確かめられませんでした"
                f"（フックの内部で想定外の例外: {type(exc).__name__}）。"
            )
        )
