"""621E6: the differential comparator can be pointed at the case book alone.

``compare_reports`` answers "are these two reports the same". The golden mode added
in 621E6 answers a narrower question that survives the retirement of the Python
runner: "does this one Rust report still reproduce ``contracts/differential/cases.json``".
The case book's ``expected`` is the only golden there, so this module pins four
things separately:

* a real, agreeing 17-case report passes, and the hash it publishes is the one the
  old comparator publishes for the same report (the two chains can be cross-checked);
* an *honest* disagreement (actual changed, row and report ``ok`` lowered to match)
  is a mismatch: exit 1 with ``ok=false``;
* a dishonest one (actual changed, verdict left at ``true``) is invalid input, not a
  mismatch — as are a rewritten ``expected``, a different id or count, a non-boolean
  verdict, and a row that borrows or omits the math ``kind``;
* nothing but a float ``required_width_mil`` value is ever relaxed.

The module also keeps the old two-positional CLI honest: ``--cases`` there is a usage
error rather than a silently ignored flag. And it pins the two delivery rules 699A
added: golden ``--output`` is create-new-only (an existing path is refused before the
input is even read, and left byte-identical — never deleted, renamed or overwritten),
and a final write that fails is exit 2 with one stderr line and empty stdout in
**both** forms, because a comparison that cannot be delivered is not a mismatch.
"""

from __future__ import annotations

import ast
import copy
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from tools.differential_compare import (
    GOLDEN_COMPARISON_SCHEMA,
    MATH_KIND,
    compare_report_to_cases,
    compare_reports,
    main as compare_main,
    write_new_text_lf,
)
from tools.contract_validate import load_path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "contracts" / "differential" / "cases.json"
BINARY = ROOT / "rust" / "target" / "debug" / (
    "boardwise-cli.exe" if sys.platform == "win32" else "boardwise-cli"
)
MATH_WIDTH_OPERATION = "required_width_mil"


def _book() -> dict[str, Any]:
    return load_path(CASES)


def _report_from_book(book: dict[str, Any], runner: str = "rust") -> dict[str, Any]:
    """An honest report that agrees with the book: ``actual`` is ``expected``.

    Only a ``review-math-sample`` row states its ``kind``, which is the shape both
    runners actually emit (``tests/test_621a_review_math_differential.py``).
    """
    cases: list[dict[str, Any]] = []
    for case in book["cases"]:
        row: dict[str, Any] = {
            "id": case["id"],
            "expected": copy.deepcopy(case["expected"]),
            "actual": copy.deepcopy(case["expected"]),
            "ok": True,
        }
        if case["kind"] == MATH_KIND:
            row["kind"] = MATH_KIND
        cases.append(row)
    return {"schema": "boardwise.differential-report/1", "runner": runner, "ok": True, "cases": cases}


def _math_row(report: dict[str, Any], query_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The ``review-math-sample`` row holding ``query_id``, and that result."""
    for row in report["cases"]:
        if row.get("kind") != MATH_KIND:
            continue
        for result in row["actual"]["results"]:
            if result["queryId"] == query_id:
                return row, result
    raise AssertionError(f"no math result {query_id!r} in the report")


def _write(path: Path, value: Any) -> Path:
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


def _minimal_book(expected: Any) -> dict[str, Any]:
    """One ``review-math-sample`` case, for the tolerance probes below."""
    return {
        "schema": "boardwise.differential-cases/1",
        "cases": [{"id": "m", "kind": MATH_KIND, "expected": expected}],
    }


def _minimal_report(expected: Any, actual: Any, *, ok: bool) -> dict[str, Any]:
    return {
        "schema": "boardwise.differential-report/1",
        "runner": "rust",
        "ok": ok,
        "cases": [
            {
                "id": "m",
                "kind": MATH_KIND,
                "expected": copy.deepcopy(expected),
                "actual": copy.deepcopy(actual),
                "ok": ok,
            }
        ],
    }


# ---------------------------------------------------------------------------
# The agreeing case
# ---------------------------------------------------------------------------


def test_the_seventeen_case_book_passes_and_publishes_the_old_hash() -> None:
    book = _book()
    rust = _report_from_book(book)
    verdict = compare_report_to_cases(rust, book)
    assert verdict["schema"] == GOLDEN_COMPARISON_SCHEMA
    assert verdict["ok"] is True
    assert verdict["caseCount"] == 17
    assert verdict["rustRunner"] == "rust"
    assert isinstance(verdict["normalization"], str) and verdict["normalization"]
    # The same report through the old chain: the hashes must be the same number, or
    # the two chains would be describing two different normalizations.
    old = compare_reports(_report_from_book(book, runner="python"), rust)
    assert old["ok"] is True
    assert verdict["rustNormalizedSha256"] == old["rustNormalizedSha256"]


def test_the_golden_verdict_carries_no_python_side_fields() -> None:
    book = _book()
    verdict = compare_report_to_cases(_report_from_book(book), book)
    assert "pythonRunner" not in verdict
    assert "pythonNormalizedSha256" not in verdict


@pytest.mark.skipif(
    not BINARY.is_file(),
    reason="Rust CLI is not built (cargo build -p boardwise-cli); a skip is not acceptance",
)
def test_a_real_rust_report_passes_and_matches_the_old_hash(tmp_path: Path) -> None:
    output = tmp_path / "rust-differential.json"
    completed = subprocess.run(
        [str(BINARY), "differential", "--output", str(output)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert completed.returncode == 0, completed.stderr
    book = _book()
    rust = load_path(output)
    verdict = compare_report_to_cases(rust, book)
    assert verdict["ok"] is True
    assert verdict["caseCount"] == 17
    old = compare_reports(_report_from_book(book, runner="python"), rust)
    assert verdict["rustNormalizedSha256"] == old["rustNormalizedSha256"]
    assert old["rustNormalizedSha256"] == old["pythonNormalizedSha256"]


# ---------------------------------------------------------------------------
# An honest disagreement is a mismatch: exit 1, ok=false
# ---------------------------------------------------------------------------


def test_a_changed_actual_on_an_honest_report_is_a_mismatch() -> None:
    book = _book()
    rust = _report_from_book(book)
    row = rust["cases"][0]
    row["actual"]["findingCount"] = 3
    row["ok"] = False
    rust["ok"] = False
    verdict = compare_report_to_cases(rust, book)
    assert verdict["ok"] is False
    assert verdict["caseCount"] == 17


def test_a_changed_actual_outside_the_width_tolerance_is_a_mismatch() -> None:
    book = _book()
    rust = _report_from_book(book)
    row, result = _math_row(rust, "w53p8")
    result["value"] += 1e-6
    row["ok"] = False
    rust["ok"] = False
    assert compare_report_to_cases(rust, book)["ok"] is False


def test_a_width_inside_the_tolerance_is_still_a_match() -> None:
    book = _book()
    rust = _report_from_book(book)
    # 5e-10 is inside the one tolerance the contract states, and the row's own
    # verdict (`true`) is the one that rule reaches, so this must stay a match.
    _, result = _math_row(rust, "w53p8")
    result["value"] += 5e-10
    assert compare_report_to_cases(rust, book)["ok"] is True


def test_a_width_at_the_tolerance_boundary_is_a_match_and_beyond_is_not() -> None:
    expected = {"schema": "boardwise.review-math/1", "results": [
        {"queryId": "q", "operation": MATH_WIDTH_OPERATION, "value": 0.0, "displayMil": "0.0"},
    ]}
    book = _minimal_book(expected)
    at = copy.deepcopy(expected)
    at["results"][0]["value"] = 1e-9
    assert compare_report_to_cases(_minimal_report(expected, at, ok=True), book)["ok"] is True
    over = copy.deepcopy(expected)
    over["results"][0]["value"] = 2e-9
    assert compare_report_to_cases(_minimal_report(expected, over, ok=False), book)["ok"] is False


# ---------------------------------------------------------------------------
# Invalid input: refused, never reported as a mismatch
# ---------------------------------------------------------------------------


def test_a_dishonest_verdict_on_a_changed_actual_is_invalid_input() -> None:
    book = _book()
    rust = _report_from_book(book)
    rust["cases"][0]["actual"]["findingCount"] = 3
    with pytest.raises(ValueError, match="verdict its own values do not support"):
        compare_report_to_cases(rust, book)


def test_a_rewritten_report_expected_is_invalid_input() -> None:
    book = _book()
    rust = _report_from_book(book)
    rust["cases"][0]["expected"]["findingCount"] = 3
    with pytest.raises(ValueError, match="carries an expected that is not the case book"):
        compare_report_to_cases(rust, book)


def test_a_rewritten_case_book_expected_is_invalid_input() -> None:
    book = _book()
    rust = _report_from_book(book)
    book["cases"][0]["expected"]["findingCount"] = 3
    with pytest.raises(ValueError, match="carries an expected that is not the case book"):
        compare_report_to_cases(rust, book)


def test_a_report_expected_differing_only_below_the_tolerance_is_still_invalid() -> None:
    """The golden is never normalized: only an ``actual`` value ever is."""
    expected = {"schema": "boardwise.review-math/1", "results": [
        {"queryId": "q", "operation": MATH_WIDTH_OPERATION, "value": 10.0, "displayMil": "10.0"},
    ]}
    book = _minimal_book(expected)
    rust = _minimal_report(expected, expected, ok=True)
    rust["cases"][0]["expected"]["results"][0]["value"] = 10.0 + 5e-10
    with pytest.raises(ValueError, match="carries an expected that is not the case book"):
        compare_report_to_cases(rust, book)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda r, b: r["cases"][1].update(id="layout-plan-geometry-typo"), "not the same book in order"),
        (lambda r, b: r["cases"].pop(), "different case count"),
        (lambda r, b: b["cases"].pop(), "different case count"),
        (lambda r, b: r["cases"][0].update(ok=1), r"cases\[0\]\.ok must be a JSON boolean"),
        (lambda r, b: r["cases"][0].update(ok="true"), r"cases\[0\]\.ok must be a JSON boolean"),
        (lambda r, b: r.update(ok=True if not r["ok"] else False), "top-level verdict"),
        (lambda r, b: r.update(ok=1), "report ok must be a JSON boolean"),
        (lambda r, b: r.update(runner="python"), "expected runner 'rust'"),
        (lambda r, b: r.update(schema="boardwise.differential-report/2"), "unexpected report schema"),
        (lambda r, b: b.update(schema="boardwise.differential-cases/2"), "unexpected case book schema"),
        (lambda r, b: b["cases"][0].pop("expected"), "states no expected"),
    ],
)
def test_report_and_book_identity_failures_are_refused(mutate: Any, message: str) -> None:
    book = _book()
    rust = _report_from_book(book)
    mutate(rust, book)
    with pytest.raises(ValueError, match=message):
        compare_report_to_cases(rust, book)


def test_a_math_row_must_state_its_kind() -> None:
    book = _book()
    rust = _report_from_book(book)
    for row in rust["cases"]:
        if row.get("kind") == MATH_KIND:
            del row["kind"]
            break
    with pytest.raises(ValueError, match="must state kind"):
        compare_report_to_cases(rust, book)


def test_a_math_row_may_not_borrow_another_kind_name() -> None:
    book = _book()
    rust = _report_from_book(book)
    for row in rust["cases"]:
        if row.get("kind") == MATH_KIND:
            row["kind"] = "review-report-projection"
            break
    with pytest.raises(ValueError, match="must state kind"):
        compare_report_to_cases(rust, book)


def test_a_non_math_row_may_not_borrow_the_math_kind() -> None:
    book = _book()
    rust = _report_from_book(book)
    assert "kind" not in rust["cases"][0]
    rust["cases"][0]["kind"] = MATH_KIND
    with pytest.raises(ValueError, match="only a .* row states its kind"):
        compare_report_to_cases(rust, book)


# ---------------------------------------------------------------------------
# Only a float required_width_mil is relaxed
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("operation", "value"),
    [
        ("required_spacing_mil", 10.0 + 5e-10),
        (MATH_WIDTH_OPERATION, 10),
        (MATH_WIDTH_OPERATION, 10.0 + 5e-10),
        (MATH_WIDTH_OPERATION, True),
    ],
)
def test_nothing_but_a_float_width_gets_the_tolerance(operation: str, value: Any) -> None:
    expected = {"schema": "boardwise.review-math/1", "results": [
        {"queryId": "q", "operation": MATH_WIDTH_OPERATION, "value": 10.0, "displayMil": "10.0"},
    ]}
    actual = {"schema": "boardwise.review-math/1", "results": [
        {"queryId": "q", "operation": operation, "value": value, "displayMil": "10.0"},
    ]}
    book = _minimal_book(expected)
    relaxed = value is not True and operation == MATH_WIDTH_OPERATION and type(value) is float
    verdict = compare_report_to_cases(
        _minimal_report(expected, actual, ok=relaxed), book
    )
    assert verdict["ok"] is relaxed


def test_a_spacing_value_below_the_float_tolerance_is_invalid_not_a_match() -> None:
    """A spacing row outside tolerance and honestly reported is a mismatch."""
    expected = {"schema": "boardwise.review-math/1", "results": [
        {"queryId": "q", "operation": "required_spacing_mil", "value": 10.0, "displayMil": "10.0"},
    ]}
    actual = copy.deepcopy(expected)
    actual["results"][0]["value"] = 10.0 + 5e-10
    book = _minimal_book(expected)
    assert compare_report_to_cases(_minimal_report(expected, actual, ok=False), book)["ok"] is False
    # ... and reporting it as agreeing is refused rather than believed.
    with pytest.raises(ValueError, match="verdict its own values do not support"):
        compare_report_to_cases(_minimal_report(expected, actual, ok=True), book)


# ---------------------------------------------------------------------------
# CLI: golden mode, and the old two-report mode unchanged
# ---------------------------------------------------------------------------


def _run(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> int:
    monkeypatch.setattr(sys, "argv", ["differential_compare", *arguments])
    return compare_main()


def test_cli_golden_mode_exits_zero_and_writes_the_new_schema(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    book = _book()
    golden = _write(tmp_path / "rust-differential.json", _report_from_book(book))
    output = tmp_path / "golden-comparison.json"
    code = _run(
        monkeypatch, "--golden", str(golden), "--cases", str(CASES), "--output", str(output)
    )
    assert code == 0
    raw = output.read_bytes()
    assert b"\r" not in raw, "the comparison artifact must carry LF"
    written = json.loads(raw.decode("utf-8"))
    assert written["schema"] == GOLDEN_COMPARISON_SCHEMA
    assert written["ok"] is True
    assert raw.decode("utf-8") == capsys.readouterr().out


def test_cli_golden_mode_defaults_to_the_repository_case_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    book = _book()
    golden = _write(tmp_path / "rust-differential.json", _report_from_book(book))
    assert _run(monkeypatch, "--golden", str(golden)) == 0


def test_cli_golden_mode_mismatch_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    book = _book()
    rust = _report_from_book(book)
    rust["cases"][0]["actual"]["findingCount"] = 3
    rust["cases"][0]["ok"] = False
    rust["ok"] = False
    golden = _write(tmp_path / "rust-differential.json", rust)
    assert _run(monkeypatch, "--golden", str(golden)) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_cli_golden_mode_invalid_input_exits_two_with_no_document(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    book = _book()
    rust = _report_from_book(book)
    rust["cases"][0]["expected"]["findingCount"] = 3
    golden = _write(tmp_path / "rust-differential.json", rust)
    output = tmp_path / "golden-comparison.json"
    assert _run(
        monkeypatch, "--golden", str(golden), "--output", str(output)
    ) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error:" in captured.err
    assert not output.exists(), "a refused input must not leave a comparison document"


def test_cli_golden_mode_refuses_a_book_that_is_not_a_case_book(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    golden = _write(tmp_path / "rust-differential.json", _report_from_book(_book()))
    bad_book = _write(tmp_path / "cases.json", {"schema": "boardwise.differential-cases/1", "cases": []})
    assert _run(monkeypatch, "--golden", str(golden), "--cases", str(bad_book)) == 2


@pytest.mark.parametrize(
    "arguments",
    [
        ("--golden", "one.json", "--cases", "cases.json", "python.json", "rust.json"),
        ("--golden", "one.json", "python.json"),
        ("python.json", "--cases", "cases.json"),
        ("python.json",),
        (),
    ],
)
def test_cli_mixing_the_two_forms_is_a_usage_error(
    arguments: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(SystemExit) as raised:
        _run(monkeypatch, *arguments)
    assert raised.value.code == 2


def test_cli_old_two_report_mode_is_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    book = _book()
    python_report = _write(tmp_path / "python.json", _report_from_book(book, runner="python"))
    rust_report = _write(tmp_path / "rust.json", _report_from_book(book))
    output = tmp_path / "comparison.json"
    code = _run(
        monkeypatch, str(python_report), str(rust_report), "--output", str(output)
    )
    assert code == 0
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written["schema"] == "boardwise.differential-comparison/1"
    assert written["ok"] is True
    assert written["caseCount"] == 17
    assert written["pythonNormalizedSha256"] == written["rustNormalizedSha256"]
    assert json.loads(capsys.readouterr().out) == written


# ---------------------------------------------------------------------------
# Delivery (699A): golden --output is create-new-only, a failed write is exit 2
# ---------------------------------------------------------------------------


#: What an earlier run left behind: a document that says the golden agreed.
STALE = b'{"schema":"boardwise.golden-comparison/1","ok":true,"fromAnEarlierRun":true}\n'
#: A parent directory the two write-failure tests never create.
ABSENT_PARENT = "699a-parent-that-does-not-exist"


def test_write_new_text_lf_refuses_a_path_that_already_exists(tmp_path: Path) -> None:
    """The exclusive mode, not just a preflight ``exists()`` check.

    A check alone leaves a window in which another writer creates the file between
    the check and the open; ``x`` makes the refusal atomic and leaves the bytes
    already there alone.
    """
    target = tmp_path / "comparison.json"
    write_new_text_lf(target, "first\n")
    with pytest.raises(FileExistsError):
        write_new_text_lf(target, "second\n")
    assert target.read_bytes() == b"first\n"


def test_cli_golden_mode_refuses_an_existing_output_and_leaves_it_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Even an input that agrees with the book may not replace the document there.

    The stale file is the user's to archive: this tool does not delete it, rename it
    or overwrite it, so the only honest answer is the refusal.
    """
    golden = _write(tmp_path / "rust-differential.json", _report_from_book(_book()))
    output = tmp_path / "golden-comparison.json"
    output.write_bytes(STALE)
    assert _run(monkeypatch, "--golden", str(golden), "--output", str(output)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "choose a new path" in captured.err
    assert len(captured.err.strip().splitlines()) == 1
    assert output.read_bytes() == STALE, "an old comparison may not be touched"


def test_cli_golden_mode_refuses_the_existing_path_before_reading_the_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The refusal names the path, not the input — so the exit never masks a stale ok.

    With the input refused first, exit 2 would come with an unrelated reason while
    the earlier ``ok: true`` document stayed readable as if it described this run.
    """
    book = _book()
    rust = _report_from_book(book)
    rust["cases"][0]["expected"]["findingCount"] = 3  # invalid input on its own
    golden = _write(tmp_path / "rust-differential.json", rust)
    output = tmp_path / "golden-comparison.json"
    output.write_bytes(STALE)
    assert _run(monkeypatch, "--golden", str(golden), "--output", str(output)) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "choose a new path" in captured.err
    assert "carries an expected" not in captured.err, "the input was read before the path check"
    assert output.read_bytes() == STALE


def test_cli_golden_mode_output_write_failure_exits_two_with_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A write that cannot happen is exit 2, empty stdout, no traceback.

    Exit 1 with a traceback would read like a mismatch, and printing the document
    would announce a file that is not there. The parent directory is deliberately
    not created: this tool writes where it was told or says it cannot.
    """
    golden = _write(tmp_path / "rust-differential.json", _report_from_book(_book()))
    parent = tmp_path / ABSENT_PARENT
    assert _run(
        monkeypatch, "--golden", str(golden), "--output", str(parent / "golden.json")
    ) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert "error:" in captured.err
    assert len(captured.err.strip().splitlines()) == 1
    assert not parent.exists(), "the tool must not invent the parent directory"


def test_cli_old_two_report_mode_output_write_failure_exits_two_with_one_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The same contract for the old form: one cause, one exit code, one line."""
    book = _book()
    python_report = _write(tmp_path / "python.json", _report_from_book(book, runner="python"))
    rust_report = _write(tmp_path / "rust.json", _report_from_book(book))
    parent = tmp_path / ABSENT_PARENT
    assert _run(
        monkeypatch,
        str(python_report),
        str(rust_report),
        "--output",
        str(parent / "comparison.json"),
    ) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert "error:" in captured.err
    assert len(captured.err.strip().splitlines()) == 1
    assert not parent.exists(), "the tool must not invent the parent directory"


def test_cli_old_two_report_mode_still_overwrites_its_own_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Create-new-only is a golden-mode rule; the old form keeps its semantics."""
    book = _book()
    python_report = _write(tmp_path / "python.json", _report_from_book(book, runner="python"))
    rust_report = _write(tmp_path / "rust.json", _report_from_book(book))
    output = tmp_path / "comparison.json"
    output.write_bytes(b"an earlier comparison\n")
    assert _run(
        monkeypatch, str(python_report), str(rust_report), "--output", str(output)
    ) == 0
    assert json.loads(output.read_text(encoding="utf-8"))["ok"] is True
    capsys.readouterr()



# ---------------------------------------------------------------------------
# The dependency boundary R1 needs
# ---------------------------------------------------------------------------


def _imported_modules(source: str) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_the_module_imports_no_python_runner_or_production_projection() -> None:
    source = (ROOT / "tools" / "differential_compare.py").read_text(encoding="utf-8")
    imported = _imported_modules(source)
    for forbidden in sorted(imported):
        assert forbidden != "tools.differential", forbidden
        assert not forbidden.startswith("tools.differential."), forbidden
        assert not forbidden.startswith("boardwise"), forbidden


def test_golden_mode_runs_with_the_python_runner_unimportable() -> None:
    """R1 deletes the Python IPC/differential implementation; this chain must live.

    A meta-path blocker makes ``tools.differential`` and every ``boardwise`` module
    unimportable, then the golden comparison is run for real in that interpreter —
    so a future import of either would fail the run rather than pass a source grep.
    """
    script = """
import json
import sys
from pathlib import Path

BLOCKED = ("tools.differential", "tools.build_differential_fixtures", "boardwise")


class Blocker:
    def find_spec(self, name, path=None, target=None):
        if any(name == b or name.startswith(b + ".") for b in BLOCKED):
            raise ImportError("blocked for 621E6: " + name)
        return None


sys.meta_path.insert(0, Blocker())
sys.path.insert(0, __ROOT__)
from tools.differential_compare import compare_report_to_cases

book = json.loads(Path(__CASES__).read_text(encoding="utf-8"))
rows = []
for case in book["cases"]:
    row = {"id": case["id"], "expected": case["expected"], "actual": case["expected"], "ok": True}
    if case["kind"] == "review-math-sample":
        row["kind"] = case["kind"]
    rows.append(row)
report = {"schema": "boardwise.differential-report/1", "runner": "rust", "ok": True, "cases": rows}
verdict = compare_report_to_cases(report, book)
assert verdict["ok"] is True, verdict
assert verdict["caseCount"] == 17, verdict
assert "tools.differential" not in sys.modules, sorted(sys.modules)
assert not [name for name in sys.modules if name == "boardwise" or name.startswith("boardwise.")]
print("golden-ok")
"""
    script = script.replace("__ROOT__", repr(str(ROOT))).replace("__CASES__", repr(str(CASES)))
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert completed.returncode == 0, completed.stderr
    assert "golden-ok" in completed.stdout
