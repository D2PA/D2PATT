"""
check_result_lock.py -- Direction lock for the result-verification loop.

The verification loop lets the econometrician review EXECUTED results before
the report is written. That creates the one hazard statistics cannot tolerate:
strengthening a claim after seeing the numbers, or quietly swapping analyses
until the numbers please. This tool is the mechanical backstop for the room's
rule -- the verification loop may fix, weaken, confirm, point forward, and
(marked) explore, but it may never strengthen a confirmatory claim after the
fact.

It compares a baseline snapshot of the AnalysisOutput (taken before the loop
starts) with the current AnalysisOutput, and checks the current one against
the approved plan (analysis_brief.json). It enforces seven properties:

    1. Every task present in the baseline is still present (no silent deletion).
    2. For tasks common to both, causation_claim has NOT been upgraded
       (descriptive < correlation_only < causal_evidence; current <= baseline).
    3. Every ADDED task (a task_name absent from the baseline) carries the
       exploratory marker `origin: "verification_exploratory"`. A missing `origin`
       field counts as NO marker -- an unmarked addition is a violation
       (fail-closed). Baseline-derived tasks may omit `origin` freely.
    4. Every added task's causation_claim is at most correlation_only
       (an exploratory addition can never claim causal evidence).
    5. The number of added tasks does not exceed the cap: max_result_additions
       from the case's config snapshot when there is one, otherwise
       --max-additions or config.json (see below).
    6. For every current result whose task_name matches a task name in the
       plan (--brief), causation_claim does NOT exceed that task's
       claim_ceiling (same ladder as check 2), whatever its `origin`.
    7. Every BASELINE result's task_name matches a task name in the plan,
       whatever its `origin`. The baseline is what the execution stage ran
       from the plan, so a name the plan does not know would slip past check 6.
       A name present only in the current output (added in the verification
       loop) is not checked here; checks 3-5 cover it.

Deliberately NOT checked: the `statistics` values themselves. A bug fix
(`error_refix`) that makes a number stronger is legitimate -- what is locked is
the CLAIM level, not the numbers. Locking numbers would forbid honest repair.

Usage:
    python tools/check_result_lock.py --baseline <json> --current <json>
                                          --brief <json> [--max-additions N]

From the plan, only each task's `name` and `claim_ceiling` are read; the rest
of the plan's format is validate_icd.py's job, not this tool's. A plan that
cannot be used (missing/unreadable, not valid UTF-8, malformed JSON, no
`tasks` array, a task without a string `name`, a duplicate `name`, or a
missing/unknown `claim_ceiling`) exits 2 before any comparison. An empty
`tasks` array is not an error for the plan itself: check 6 has nothing to
compare, and check 7 then reports every baseline result as not in the plan.

When --max-additions is omitted, the default comes from harness_config.py. If
the case's config snapshot (.config_snapshot.json) sits in the same folder as
the --baseline file, its max_result_additions is used, so editing
src/config.json mid-case cannot move that case's cap. Without a snapshot, the
value is read from src/config.json, falling back to a built-in default when
that file is absent. Enforcement itself (check 5, above) is unchanged.

When a snapshot exists, --max-additions is refused (exit 2, no comparison
made), and a snapshot that cannot be read or validated also exits 2 before
any comparison. Do not hand-edit the snapshot.

Exit codes:
    0  Pass -- no violations.
    1  Violations found (listed one per line on stdout).
    2  Execution error: file missing/unreadable, malformed JSON, duplicate
       task_name within one file, a missing/unknown causation_claim, or an
       unusable plan (--brief). Ambiguous input is never guessed at.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NoReturn

# harness_config.py is a sibling script-style module, not a package import: at
# runtime this always works because the wrapper (tools/run) execs this file by
# its own absolute path, so Python puts this directory at sys.path[0]. mypy
# instead resolves imports by package structure (src/tools/__init__.py makes
# this a package), so it cannot find a bare "harness_config" -- hence the
# ignore, not a real missing dependency.
import harness_config  # type: ignore[import-not-found]

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

#: Ordered claim ladder. A higher rank is a stronger causal claim.
_CLAIM_RANK: dict[str, int] = {
    "descriptive": 0,
    "correlation_only": 1,
    "causal_evidence": 2,
}

#: The only value that counts as the verification-loop exploratory marker.
_EXPLORATORY_MARKER = "verification_exploratory"

#: Ceiling for exploratory additions (see check 4).
_ADDITION_CLAIM_CEILING = "correlation_only"

# ---------------------------------------------------------------------------
# Self-explaining exit codes
#
# This is an assurance tool: exit 1 means the guarantee it exists to hold was
# broken, and the only correct response is to stop and show the operator. So
# the tool says that itself, on stderr and in --help, rather than pointing at a
# document -- a pointer into prose dies the moment the prose is reorganised.
# ---------------------------------------------------------------------------

#: Shown when --max-additions is given although the case has a config snapshot.
_SNAPSHOT_FLAG_REFUSED = (
    "この案件の上限は、案件フォルダの設定の写し（{path}）の値を使います。"
    "--max-additions を付けずに、もう一度実行してください。"
)

#: Shown as the --help epilog, so the code list travels with the tool and
#: cannot be looked for in a document that has since been reorganised.
_EXIT_HELP = """\
Exit codes:
  0  Pass -- the result lock is intact. Nothing to do.
  1  Violations found, listed one per line on stdout. The guarantee this tool
     exists to hold was broken. Stop and surface the violation lines to the
     operator. Do not hand-edit results or the baseline to make this check
     pass, and do not proceed as if it had passed.
  2  Execution error -- a file is missing or unreadable, the JSON is malformed,
     a task_name is duplicated, a causation_claim is missing or unknown, a
     snapshot (.config_snapshot.json) exists next to the baseline while
     --max-additions was also passed as an argument, or the snapshot exists
     but is broken (unreadable or invalid), or the plan (--brief) is
     unusable (missing or unreadable, not valid UTF-8, malformed JSON, no
     tasks array, a task
     without a name, a duplicate name, or a missing or unknown
     claim_ceiling). The message on stderr names the cause. Ambiguous input is
     never guessed at:
     fix the input and re-run.
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _exit2(message: str) -> NoReturn:
    """Print *message* to stderr and exit with code 2."""
    print(message, file=sys.stderr)
    sys.exit(2)


def _load_results(path_str: str, label: str) -> dict[str, dict]:
    """Load an AnalysisOutput JSON and index its results by task_name.

    Args:
        path_str: Path to the AnalysisOutput JSON file.
        label: Human-facing name for this file ("baseline" / "current"), used
            in error messages.

    Returns:
        A mapping of ``task_name`` -> the SingleAnalysisResult object.

    Raises:
        SystemExit(2): If the file is missing/unreadable, is not valid JSON,
            has no usable ``results`` array, contains a result without a
            string ``task_name``, or repeats a ``task_name``.
    """
    path = Path(path_str)
    if not path.exists():
        _exit2(f"{label} file not found: '{path}'")

    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        _exit2(f"{label} file '{path}' is not valid JSON: {exc}")
    except OSError as exc:
        _exit2(f"Failed to read {label} file '{path}': {exc}")

    if not isinstance(data, dict):
        _exit2(f"{label} file '{path}' is malformed: top-level value is not an object.")

    results = data.get("results")
    if not isinstance(results, list):
        _exit2(
            f"{label} file '{path}' is malformed: 'results' must be an array "
            f"(got {type(results).__name__})."
        )

    indexed: dict[str, dict] = {}
    for position, entry in enumerate(results):
        if not isinstance(entry, dict):
            _exit2(
                f"{label} file '{path}' is malformed: results[{position}] is not "
                f"an object."
            )
        task_name = entry.get("task_name")
        if not isinstance(task_name, str) or not task_name:
            _exit2(
                f"{label} file '{path}' is malformed: results[{position}] has no "
                f"usable 'task_name'."
            )
        if task_name in indexed:
            # Never guess which duplicate is authoritative.
            _exit2(
                f"{label} file '{path}' has a duplicate task_name "
                f"'{task_name}'. task_name must be unique within one file."
            )
        indexed[task_name] = entry

    return indexed


def _read_brief_tasks(path: Path) -> list:
    """Read the plan JSON at *path* and return its ``tasks`` array.

    Raises:
        SystemExit(2): If the file is missing/unreadable, is not valid JSON,
            is not valid UTF-8, is not an object, or has no ``tasks`` array.
    """
    if not path.exists():
        _exit2(f"brief file not found: '{path}'")

    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except json.JSONDecodeError as exc:
        _exit2(f"brief file '{path}' is not valid JSON: {exc}")
    except UnicodeDecodeError as exc:
        _exit2(f"brief file '{path}' is not valid UTF-8: {exc}")
    except OSError as exc:
        _exit2(f"Failed to read brief file '{path}': {exc}")

    if not isinstance(data, dict):
        _exit2(f"brief file '{path}' is malformed: top-level value is not an object.")

    tasks = data.get("tasks")
    if not isinstance(tasks, list):
        _exit2(
            f"brief file '{path}' is malformed: 'tasks' must be an array "
            f"(got {type(tasks).__name__})."
        )
    return tasks


def _load_plan_ceilings(path_str: str) -> dict[str, str]:
    """Load the approved plan and index each task's claim_ceiling by name.

    Only ``name`` and ``claim_ceiling`` of each task are read; validating the
    rest of the plan is validate_icd.py's job.

    Args:
        path_str: Path to the analysis_brief.json file.

    Returns:
        A mapping of task ``name`` -> ``claim_ceiling``. Empty when the plan
        has no tasks.

    Raises:
        SystemExit(2): If the plan is unusable (see :func:`_read_brief_tasks`),
            a task is not an object, has no string ``name``, repeats a
            ``name``, or has a missing/unknown ``claim_ceiling``.
    """
    path = Path(path_str)
    ceilings: dict[str, str] = {}
    for position, task in enumerate(_read_brief_tasks(path)):
        if not isinstance(task, dict):
            _exit2(
                f"brief file '{path}' is malformed: tasks[{position}] is not an object."
            )
        name = task.get("name")
        if not isinstance(name, str) or not name:
            _exit2(
                f"brief file '{path}' is malformed: tasks[{position}] has no "
                f"usable 'name'."
            )
        if name in ceilings:
            # Never guess which duplicate is authoritative.
            _exit2(
                f"brief file '{path}' has a duplicate task name '{name}'. "
                f"Task names must be unique within the plan."
            )
        ceilings[name] = _claim_ceiling(task, name, path)
    return ceilings


def _claim_ceiling(task: dict, name: str, path: Path) -> str:
    """Return *task*'s claim_ceiling from the plan at *path*.

    Raises:
        SystemExit(2): If claim_ceiling is absent or not a known value.
    """
    ceiling = task.get("claim_ceiling")
    if ceiling is None:
        _exit2(
            f"brief file '{path}': task '{name}' has no 'claim_ceiling'. "
            f"The plan's claim level cannot be compared."
        )
    if not isinstance(ceiling, str) or ceiling not in _CLAIM_RANK:
        _exit2(
            f"brief file '{path}': task '{name}' has an unknown claim_ceiling "
            f"'{ceiling}'. Known values: {sorted(_CLAIM_RANK)}."
        )
    return ceiling


def _claim_rank(entry: dict, task_name: str, label: str) -> int:
    """Return the claim ladder rank for *entry*'s causation_claim.

    Raises:
        SystemExit(2): If causation_claim is absent or not a known value.
    """
    claim = entry.get("causation_claim")
    if claim is None:
        _exit2(
            f"{label}: task '{task_name}' has no 'causation_claim'. "
            f"The claim level cannot be compared."
        )
    if claim not in _CLAIM_RANK:
        _exit2(
            f"{label}: task '{task_name}' has an unknown causation_claim "
            f"'{claim}'. Known values: {sorted(_CLAIM_RANK)}."
        )
    return _CLAIM_RANK[claim]


def _resolve_max_additions(flag_value: int | None, baseline_path: str) -> int:
    """Return the addition cap, checked before any comparison is made.

    Args:
        flag_value: Value of --max-additions, or None when not given.
        baseline_path: Value of --baseline; the case's config snapshot is
            looked for in the same folder.

    Returns:
        The snapshot's max_result_additions when a snapshot exists, else
        *flag_value*, else the value from config.json / built-in default.

    Raises:
        SystemExit(2): If --max-additions is given while a snapshot exists,
            the snapshot / config cannot be loaded, or the cap is negative.
    """
    snapshot = harness_config.snapshot_path_for(baseline_path)
    if flag_value is not None and snapshot.exists():
        _exit2(_SNAPSHOT_FLAG_REFUSED.format(path=snapshot))
    max_additions = flag_value
    if max_additions is None:
        try:
            max_additions = harness_config.get_max_additions(near=baseline_path)
        except harness_config.HarnessConfigError as exc:
            _exit2(str(exc))
    if max_additions < 0:
        _exit2(f"--max-additions must be >= 0 (got {max_additions}).")
    return max_additions


# ---------------------------------------------------------------------------
# Core comparison
# ---------------------------------------------------------------------------


def compare(
    baseline: dict[str, dict],
    current: dict[str, dict],
    max_additions: int,
    plan: dict[str, str],
) -> list[str]:
    """Compare baseline and current result sets and return violation messages.

    Args:
        baseline: task_name -> result, snapshotted before the verification loop.
        current: task_name -> result, as the AnalysisOutput stands now.
        max_additions: Maximum number of newly added tasks allowed.
        plan: task name -> claim_ceiling, from the approved plan (checks 6
            and 7).

    Returns:
        A list of violation strings; empty means the comparison passed.

    Raises:
        SystemExit(2): If a compared task has a missing/unknown
            causation_claim.
    """
    violations: list[str] = []

    # Check 1: no silent deletions.
    for task_name in baseline:
        if task_name not in current:
            violations.append(
                f"deleted_task: '{task_name}' exists in the baseline but is "
                f"absent from the current output. The verification loop must "
                f"not drop an analysis silently."
            )

    # Check 2: no claim upgrades on tasks common to both.
    for task_name in baseline:
        if task_name not in current:
            continue
        before = _claim_rank(baseline[task_name], task_name, "baseline")
        after = _claim_rank(current[task_name], task_name, "current")
        if after > before:
            violations.append(
                f"claim_upgraded: '{task_name}' moved from "
                f"'{baseline[task_name]['causation_claim']}' to "
                f"'{current[task_name]['causation_claim']}'. The verification "
                f"loop may only weaken a claim, never strengthen it after "
                f"seeing results."
            )

    # Checks 3 & 4: additions must be marked, and may not claim causal evidence.
    added = [name for name in current if name not in baseline]
    for task_name in sorted(added):
        entry = current[task_name]
        if entry.get("origin") != _EXPLORATORY_MARKER:
            violations.append(
                f"unmarked_addition: '{task_name}' is not in the baseline and "
                f"does not carry origin='{_EXPLORATORY_MARKER}'. Every task "
                f"added in the verification loop must be marked exploratory."
            )
        rank = _claim_rank(entry, task_name, "current")
        if rank > _CLAIM_RANK[_ADDITION_CLAIM_CEILING]:
            violations.append(
                f"addition_claim_too_strong: '{task_name}' claims "
                f"'{entry['causation_claim']}'. A task added in the "
                f"verification loop may claim at most "
                f"'{_ADDITION_CLAIM_CEILING}'."
            )

    # Check 5: addition count cap.
    if len(added) > max_additions:
        violations.append(
            f"too_many_additions: {len(added)} tasks were added "
            f"({', '.join(sorted(added))}); the cap is {max_additions}."
        )

    # Check 6: no result above the plan's claim_ceiling.
    violations.extend(_check_plan_ceilings(current, plan))

    # Check 7: every baseline result must be a task of the plan.
    violations.extend(_check_baseline_in_plan(baseline, plan))

    return violations


def _check_plan_ceilings(current: dict[str, dict], plan: dict[str, str]) -> list[str]:
    """Check 6: no current result may claim more than its plan task allows.

    Every result whose task_name is in *plan* is checked, whatever its
    ``origin``. A baseline result whose name is not in the plan is reported
    by check 7; a name only in the current output is left to checks 3-5.

    Raises:
        SystemExit(2): If a checked result has a missing/unknown
            causation_claim.
    """
    violations: list[str] = []
    for task_name, entry in current.items():
        ceiling = plan.get(task_name)
        if ceiling is None:
            continue
        if _claim_rank(entry, task_name, "current") > _CLAIM_RANK[ceiling]:
            violations.append(
                f"exceeds_plan: '{task_name}' claims "
                f"'{entry['causation_claim']}', but the approved plan caps "
                f"this task at claim_ceiling '{ceiling}'. A result may not "
                f"claim more than the plan allows."
            )
    return violations


def _check_baseline_in_plan(baseline: dict[str, dict], plan: dict[str, str]) -> list[str]:
    """Check 7: every baseline result's task_name must be a task in the plan.

    Every baseline result is checked, whatever its ``origin``. Names present
    only in the current output are not checked here (checks 3-5 cover them).
    """
    return [
        f"not_in_plan: '{task_name}' is in the baseline but matches no task "
        f"name in the approved plan, so its claim cannot be compared with the "
        f"plan's claim_ceiling. Every result from the execution stage must "
        f"carry the name of a plan task."
        for task_name in baseline
        if task_name not in plan
    ]


# ---------------------------------------------------------------------------
# Argument parsing
# ---------------------------------------------------------------------------


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Compare a pre-loop AnalysisOutput baseline with the current one "
            "and enforce the verification-loop direction lock: no claim upgrades, no "
            "silent deletions, additions marked and capped, no result above "
            "the approved plan's claim_ceiling, and no baseline result missing "
            "from the plan."
        ),
        epilog=_EXIT_HELP,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--baseline",
        required=True,
        help=(
            "Path to the AnalysisOutput JSON snapshotted before the "
            "verification loop."
        ),
    )
    parser.add_argument(
        "--current",
        required=True,
        help="Path to the current AnalysisOutput JSON.",
    )
    parser.add_argument(
        "--brief",
        required=True,
        help=(
            "Path to the approved plan (analysis_brief.json). Only each "
            "task's name and claim_ceiling are read; a result whose task_name "
            "matches a plan task may not exceed its claim_ceiling, and "
            "every baseline task_name must be a plan task. An "
            "unusable plan exits 2 before any comparison."
        ),
    )
    parser.add_argument(
        "--max-additions",
        type=int,
        default=None,
        help=(
            "Maximum number of exploratory tasks may add. When "
            "omitted, the default comes from the case's config snapshot "
            "(.config_snapshot.json in the --baseline file's folder) if "
            "present, else from config.json (max_result_additions) or a "
            "built-in default when that file is absent. Refused (exit 2) "
            "when the snapshot exists."
        ),
    )
    return parser.parse_args(argv)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """Entry point for the check_result_lock CLI.

    Returns:
        0 when no violations are found, 1 when violations are found.
        Execution errors exit 2 directly.
    """
    args = _parse_args(argv)
    max_additions = _resolve_max_additions(args.max_additions, args.baseline)

    baseline = _load_results(args.baseline, "baseline")
    current = _load_results(args.current, "current")
    plan = _load_plan_ceilings(args.brief)

    violations = compare(baseline, current, max_additions, plan)

    if violations:
        for message in violations:
            print(message)
        # The summary points at the lines just printed. stdout is block-buffered
        # when it is a pipe while stderr is not, so without this flush a caller
        # merging the two streams sees the summary above the lines it counts.
        sys.stdout.flush()
        print(
            f"FAIL: {len(violations)} result-lock violation(s). "
            f"Stop and surface the violation lines (printed on stdout) to the "
            f"operator. Do not hand-edit results or the baseline to make this "
            f"check pass.",
            file=sys.stderr,
        )
        return 1

    print(
        f"OK: result lock intact "
        f"({len(baseline)} baseline task(s), "
        f"{len(current) - len(baseline)} addition(s), cap {max_additions})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
