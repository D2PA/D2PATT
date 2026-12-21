"""
harness_config.py -- Shared config.json reader for the harness's round/addition caps.

Design principle: "control by LLM, guarantee by script." round_counter.py and
check_result_lock.py each enforce a numeric cap (design-loop rounds,
mayor-design-loop rounds, verification-loop rounds, exploratory result
additions, mayor-report-loop rounds) deterministically. The
caps themselves used to be hardcoded constants; this module lets a municipal
operator edit them in one place (src/config.json) while keeping enforcement in
the CLIs, unchanged.

Config file path resolution, in precedence order:
    1. HARNESS_CONFIG_PATH environment variable (used by tests so the real
       src/config.json is never read or polluted).
    2. <this file's parent>/../config.json (i.e. src/config.json), resolved
       from __file__ so it does not depend on the current working directory.

Config file shape (all keys optional; a missing file is not an error). Each
key maps to an object, not a bare number, so a human (or the PM, reading it
aloud in chat) can see what the value is for without leaving the file:
    {
        "design_max_rounds": {
            "value": 3,
            "description": "何のための値かを説明する日本語の文章（省略可）"
        },
        "mayor_design_max_rounds": {"value": 3, "description": "..."},
        "verification_max_rounds": {"value": 2, "description": "..."},
        "max_result_additions": {"value": 2, "description": "..."},
        "mayor_report_max_rounds": {"value": 2, "description": "..."}
    }
"description" may be omitted entirely (an operator who deletes it by mistake
must not lose the feature); "value" may not be.

Each key also has a maximum (see _KEY_MAXIMUMS). This is not a business rule
about how many rounds or additions are appropriate -- it is a sanity check
that catches an operator's typo in config.json (e.g. an extra digit) before it
turns into a needlessly long or expensive run. The ceiling is generous
relative to the built-in defaults (3, 3, 2, 2, 2); a legitimate use is not expected
to ever need to reach it. If one genuinely does, the fix is to edit
_KEY_MAXIMUMS in this file, not to work around the check.

Per-case snapshot (.config_snapshot.json): write_snapshot() copies the
resolved values (the flat {key: int} dict load_config() returns) into a case
folder once, at the start of a case. From then on get_max_rounds() /
get_max_additions(), given near=<a file in that folder>, read the snapshot
instead of config.json, so an edit to config.json mid-case cannot move that
case's caps. write_snapshot() never overwrites an existing snapshot.

This module never calls sys.exit() from load_config() / get_max_rounds() /
get_max_additions() / write_snapshot() / load_snapshot(). All config problems -- a corrupt file, an unknown key, a
value of the wrong type, a value outside its [minimum, maximum] range -- are
raised as HarnessConfigError so the calling CLI decides the exit code and
wording. The small main() CLI at the bottom of this file is the one exception:
it exists only so an operator can mechanically confirm a hand- or chat-driven
edit to config.json is valid, and it does call sys.exit() like the other
tools' CLIs.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import NoReturn, cast

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Default config file location, relative to this module (tools/ -> src/config.json).
DEFAULT_CONFIG_PATH = Path(__file__).parent.parent / "config.json"

#: Environment variable that, when set, overrides DEFAULT_CONFIG_PATH (for tests).
_CONFIG_PATH_ENV = "HARNESS_CONFIG_PATH"

#: File name of the per-case snapshot of the resolved config values.
SNAPSHOT_FILENAME = ".config_snapshot.json"

#: Built-in values used for any key the config file does not set, and for the
#: whole config when the file does not exist at all.
_BUILTIN_DEFAULTS: dict[str, int] = {
    "design_max_rounds": 3,
    "mayor_design_max_rounds": 3,
    "verification_max_rounds": 2,
    "max_result_additions": 2,
    "mayor_report_max_rounds": 2,
}

#: Minimum legal value per key. max_result_additions alone allows 0, matching
#: check_result_lock.py's own --max-additions floor.
_KEY_MINIMUMS: dict[str, int] = {
    "design_max_rounds": 1,
    "mayor_design_max_rounds": 1,
    "verification_max_rounds": 1,
    "max_result_additions": 0,
    "mayor_report_max_rounds": 1,
}

#: Maximum legal value per key. This is not a business rule -- it is a sanity
#: ceiling that catches an operator's input mistake (e.g. an extra digit) in
#: config.json before it turns into a very long or very expensive run. It is
#: generous relative to the built-in defaults (3, 3, 2, 2, 2): a legitimate use is
#: not expected to ever need this much headroom.
_KEY_MAXIMUMS: dict[str, int] = {
    "design_max_rounds": 10,
    "mayor_design_max_rounds": 10,
    "verification_max_rounds": 10,
    "max_result_additions": 10,
    "mayor_report_max_rounds": 10,
}

#: Maps a round_counter.py --phase tag to the config key that supplies its
#: default --max-rounds.
_PHASE_TO_KEY: dict[str, str] = {
    "design": "design_max_rounds",
    "mayor_design": "mayor_design_max_rounds",
    "verification": "verification_max_rounds",
    "mayor_report": "mayor_report_max_rounds",
}


class HarnessConfigError(Exception):
    """Raised for any problem loading or validating src/config.json.

    Callers (the round_counter.py / check_result_lock.py CLIs) catch this and
    decide their own exit code and message wrapping; this module never exits
    the process itself.
    """


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _config_path() -> Path:
    """Return the active config file path.

    Precedence: the HARNESS_CONFIG_PATH env override (tests), then
    DEFAULT_CONFIG_PATH (src/config.json).
    """
    override = os.environ.get(_CONFIG_PATH_ENV)
    if override:
        return Path(override)
    return DEFAULT_CONFIG_PATH


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def load_config() -> dict[str, int]:
    """Load and validate src/config.json, merged over the built-in defaults.

    Returns:
        A dict with all five keys (``design_max_rounds``,
        ``mayor_design_max_rounds``, ``verification_max_rounds``,
        ``max_result_additions``, ``mayor_report_max_rounds``) set to
        integers: the value from the config file where present and valid,
        otherwise the built-in default.

    Raises:
        HarnessConfigError: If the config file exists but is unparseable,
            has a non-object top level, names an unknown key, gives a known
            key something other than a ``{"value": ..., "description": ...}``
            object, gives that object an unknown field or omits ``value``,
            gives ``value`` a non-integer (or bool) value or one outside its
            [minimum, maximum] range, or gives ``description`` a non-string
            value.
    """
    path = _config_path()
    if not path.exists():
        return dict(_BUILTIN_DEFAULTS)

    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        raise HarnessConfigError(
            f"設定ファイル '{path}' は不正な JSON です: {exc}"
        ) from exc
    except OSError as exc:
        raise HarnessConfigError(
            f"設定ファイル '{path}' を読み込めませんでした: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise HarnessConfigError(
            f"設定ファイル '{path}' の形式が不正です: 最上位の値はオブジェクトである"
            f"必要があります（実際の型: {type(data).__name__}）。"
        )

    unknown_keys = sorted(set(data) - set(_BUILTIN_DEFAULTS))
    if unknown_keys:
        raise HarnessConfigError(
            f"設定ファイル '{path}' に未知のキーがあります: {unknown_keys}。"
            f"使えるキーは {sorted(_BUILTIN_DEFAULTS)} です。"
            f"打ち間違いの可能性があるため、値を無視せずエラーにしています。"
        )

    merged = dict(_BUILTIN_DEFAULTS)
    for key, entry in data.items():
        if not isinstance(entry, dict):
            raise HarnessConfigError(
                f"設定ファイル '{path}' のキー '{key}' はオブジェクト"
                f'（{{"value": ..., "description": ...}}）である必要があります'
                f"（実際の型: {type(entry).__name__}）。"
            )

        unknown_fields = sorted(set(entry) - {"value", "description"})
        if unknown_fields:
            raise HarnessConfigError(
                f"設定ファイル '{path}' のキー '{key}' に未知の項目があります: "
                f"{unknown_fields}。使える項目は ['description', 'value'] です。"
                f"打ち間違いの可能性があるため、値を無視せずエラーにしています。"
            )

        if "value" not in entry:
            raise HarnessConfigError(
                f"設定ファイル '{path}' のキー '{key}' に 'value' がありません。"
            )
        value = entry["value"]

        # bool is a subclass of int; reject it explicitly to catch type drift.
        if not isinstance(value, int) or isinstance(value, bool):
            raise HarnessConfigError(
                f"設定ファイル '{path}' のキー '{key}' は整数である必要があります"
                f"（実際の型: {type(value).__name__}）。"
            )
        minimum = _KEY_MINIMUMS[key]
        if value < minimum:
            raise HarnessConfigError(
                f"設定ファイル '{path}' のキー '{key}' は {minimum} 以上である"
                f"必要があります（指定値: {value}）。"
            )
        maximum = _KEY_MAXIMUMS[key]
        if value > maximum:
            raise HarnessConfigError(
                f"設定ファイル '{path}' のキー '{key}' は {maximum} 以下である"
                f"必要があります（指定値: {value}）。意図的に大きな値が必要な"
                f"場合は、コードの `_KEY_MAXIMUMS` を見直してください。"
            )

        description = entry.get("description")
        if description is not None and not isinstance(description, str):
            raise HarnessConfigError(
                f"設定ファイル '{path}' のキー '{key}' の 'description' は文字列で"
                f"ある必要があります（実際の型: {type(description).__name__}）。"
            )

        merged[key] = value

    return merged


def snapshot_path_for(path: str | Path) -> Path:
    """Return the snapshot path in the same folder as *path*.

    The file's existence is not checked.

    Args:
        path: Any file path in the case folder (e.g. a state file).
    """
    return Path(path).parent / SNAPSHOT_FILENAME


def write_snapshot(path: str | Path) -> dict[str, int]:
    """Write the resolved config values to the snapshot file *path*.

    Args:
        path: The snapshot file itself (normally
            <case folder>/.config_snapshot.json).

    Returns:
        The values written (the dict load_config() returned).

    Raises:
        HarnessConfigError: If load_config() fails validation (nothing is
            written), if the folder of *path* does not exist, or if *path*
            already exists (the existing file is left unchanged), or if
            writing fails (a file created by this call is removed first).
    """
    config = load_config()
    target = Path(path)
    if not target.parent.is_dir():
        raise HarnessConfigError(
            f"設定の写しを置くフォルダ（{target.parent}）がありません。"
            f"案件フォルダを作ってから、もう一度実行してください。"
        )
    already_exists = (
        f"この案件の設定の写し（{target}）はすでにあります。"
        f"案件の途中では、上限の設定を変えられません。"
    )
    if target.exists():
        raise HarnessConfigError(already_exists)
    is_created = False
    try:
        # "x" creates the file only if it does not exist yet: never overwrite.
        with open(target, "x", encoding="utf-8") as fh:
            is_created = True
            json.dump(config, fh, ensure_ascii=False)
    except FileExistsError as exc:
        raise HarnessConfigError(already_exists) from exc
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        if is_created:
            # Remove the partial file this call created; otherwise the next
            # run would stop at M1 or M3.
            reason = _discard_partial(target, reason)
        raise HarnessConfigError(
            f"設定の写し（{target}）を書き込めません（{reason}）。"
        ) from exc
    return config


def _discard_partial(target: Path, reason: str) -> str:
    """Remove the partial snapshot *target* and return the M4 reason text.

    If the removal itself fails, a note saying so is appended to *reason*.
    """
    try:
        target.unlink()
    except OSError:
        return f"{reason}。作りかけのファイルを消せませんでした"
    return reason


def _snapshot_problem(data: object) -> str | None:
    """Return a short reason why parsed snapshot *data* is invalid, or None."""
    if not isinstance(data, dict):
        return "いちばん外側がオブジェクトではありません"
    missing = sorted(set(_BUILTIN_DEFAULTS) - set(data))
    if missing:
        return f"項目が足りません（{'、'.join(missing)}）"
    unknown = sorted(set(data) - set(_BUILTIN_DEFAULTS))
    if unknown:
        return f"知らない項目があります（{'、'.join(unknown)}）"
    for key in sorted(data):
        value = data[key]
        # bool is a subclass of int; reject it explicitly to catch type drift.
        if not isinstance(value, int) or isinstance(value, bool):
            return f"値が整数ではありません（{key}）"
        if not _KEY_MINIMUMS[key] <= value <= _KEY_MAXIMUMS[key]:
            return f"値が範囲の外にあります（{key}）"
    return None


def load_snapshot(path: str | Path) -> dict[str, int]:
    """Read and validate the snapshot file *path*.

    Args:
        path: The snapshot file itself.

    Returns:
        A dict with exactly the five keys, each an integer within its
        [minimum, maximum] range.

    Raises:
        HarnessConfigError: If the file cannot be read or parsed as JSON,
            its top level is not an object, its keys differ from the
            built-in keys, or a value is not an integer (bools included) or
            is outside its range.
    """
    target = Path(path)
    data: object = None
    try:
        with open(target, encoding="utf-8") as fh:
            data = json.load(fh)
    except ValueError:  # JSONDecodeError and UnicodeDecodeError
        reason: str | None = "JSON として読み込めません"
    except OSError:
        reason = "ファイルを開けません"
    else:
        reason = _snapshot_problem(data)
    if reason is not None:
        raise HarnessConfigError(
            f"案件フォルダの設定の写し（{target}）を読み込めません（{reason}）。"
            f"写しを書き換えずに、この説明を課長に示してください。"
        )
    return cast("dict[str, int]", data)


def _resolved(near: str | Path | None) -> dict[str, int]:
    """Return the snapshot beside *near* if there is one, else load_config()."""
    if near is not None:
        snapshot = snapshot_path_for(near)
        if snapshot.exists():
            return load_snapshot(snapshot)
    return load_config()


def get_max_rounds(phase: str, near: str | Path | None = None) -> int:
    """Return the default --max-rounds for round_counter.py's *phase* tag.

    Args:
        phase: The --phase tag ("design", "mayor_design", "verification" or
            "mayor_report").
        near: Optional file path. When a snapshot exists in its folder, the
            snapshot's value is used instead of config.json.

    Returns:
        The snapshot's, the configured, or the built-in default round cap
        for that phase.

    Raises:
        HarnessConfigError: If *phase* is not a recognised tag, or if
            load_snapshot() / load_config() fails validation.
    """
    key = _PHASE_TO_KEY.get(phase)
    if key is None:
        raise HarnessConfigError(
            f"未知の --phase '{phase}' には既定の上限がありません。"
            f"--max-rounds を明示するか、'design'、'mayor_design'、"
            f"'verification'、'mayor_report' のどれかを使ってください。"
        )
    return _resolved(near)[key]


def get_max_additions(near: str | Path | None = None) -> int:
    """Return the default --max-additions for check_result_lock.py.

    Args:
        near: Optional file path. When a snapshot exists in its folder, the
            snapshot's value is used instead of config.json.

    Raises:
        HarnessConfigError: If load_snapshot() / load_config() fails
            validation.
    """
    return _resolved(near)["max_result_additions"]


# ---------------------------------------------------------------------------
# Main
#
# load_config() / get_max_rounds() / get_max_additions() never call
# sys.exit() -- that discipline is for the library API, which round_counter.py
# and check_result_lock.py call mid-CLI-run and must be able to handle
# themselves. main() below is the one place in this file that behaves like a
# standalone CLI (matching round_counter.py / check_result_lock.py's own
# Main sections), so it alone uses _exit2 / _EXIT_HELP.
# ---------------------------------------------------------------------------

#: Shown as the --help epilog, so the code list travels with the tool and
#: cannot be looked for in a document that has since been reorganised.
_EXIT_HELP = """\
Exit codes:
  0  Success. stdout is the resolved {"design_max_rounds": ...,
     "mayor_design_max_rounds": ..., "verification_max_rounds": ...,
     "max_result_additions": ..., "mayor_report_max_rounds": ...} JSON.
     With --write-snapshot, stdout is the same JSON: the values written.
  2  config.json exists but is invalid. The reason is on stderr; fix
     config.json and re-run -- do not guess at the resolved values.
     With --write-snapshot, also: the snapshot already exists (a case's caps
     cannot be changed mid-case; the file is left unchanged), or the folder
     to put it in does not exist (create the case folder and re-run).
"""


def _exit2(message: str) -> NoReturn:
    """Print *message* to stderr and exit with code 2."""
    print(message, file=sys.stderr)
    sys.exit(2)


def main(argv: list[str] | None = None) -> int:
    """Resolve and print src/config.json (merged over built-in defaults).

    Without flags, this exists so an operator (or the PM acting on their
    behalf) can mechanically confirm a hand- or chat-driven edit to
    config.json is valid, and see the resulting values, before proceeding.
    With --write-snapshot <path>, the resolved values are also written to
    that snapshot file (never overwriting one that exists).

    Returns:
        0 on success (resolved or written config printed as one JSON line to
        stdout).
    """
    parser = argparse.ArgumentParser(
        description=(
            "Resolve and print src/config.json (merged over built-in "
            "defaults) as a single JSON line. Used to mechanically confirm "
            "a hand- or chat-driven edit to config.json is valid."
        ),
        epilog=_EXIT_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--write-snapshot",
        metavar="PATH",
        default=None,
        help=(
            "Also write the resolved values to this snapshot file "
            f"(normally <case folder>/{SNAPSHOT_FILENAME}). An existing "
            "snapshot is never overwritten."
        ),
    )
    args = parser.parse_args(argv)
    try:
        if args.write_snapshot is not None:
            config = write_snapshot(args.write_snapshot)
        else:
            config = load_config()
    except HarnessConfigError as exc:
        _exit2(str(exc))
    print(json.dumps(config, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
