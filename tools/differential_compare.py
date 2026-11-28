"""Compare normalized Python/Rust differential reports.

Only two things are normalized, and both are stated here because a comparison is
only as honest as its normalization:

* the ``runner`` field, removed from **both** reports for every case kind;
* a ``review-math-sample`` result row's raw ``value`` — and nothing else. When both
  sides state ``operation: required_width_mil`` for the same ``queryId`` and both
  values are JSON **floats** within the absolute tolerance ``1e-9``, the actual
  value is replaced by the golden's before the bytes are hashed. The row's own
  ``ok`` is re-derived with that same algorithm, so a runner that reported a
  verdict its values do not support is refused rather than trusted.

Every other kind, and every other field — a spacing ``value``, ``displayMil``, the
ids, the row order, the schema, ``null``, ``true`` vs ``1``, ``1`` vs ``1.0`` —
stays byte-exact: canonical bytes decide it, with no epsilon anywhere.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from tools.contract_validate import ensure_finite, load_path

REPORT_SCHEMA = "boardwise.differential-report/1"
COMPARISON_SCHEMA = "boardwise.differential-comparison/1"
#: The one case kind (621A) whose rows carry a report-level ``kind`` and whose
#: arithmetic is compared with a tolerance. Every other kind keeps the exact
#: canonical-byte comparison it always had.
MATH_KIND = "review-math-sample"
#: The one operation whose raw ``value`` is allowed a tolerance: an IPC-2221
#: conductor width is a transcendental expression (``A^0.725`` inverted), so two
#: correct implementations in two languages may differ in the last bits.
MATH_WIDTH_OPERATION = "required_width_mil"
#: The absolute tolerance, and the *only* one: 1e-9, on that one raw number.
#: It is not a comparator epsilon — nothing else in this module is relaxed by it.
MATH_VALUE_TOLERANCE = 1e-9


def canonical_bytes(value: Any) -> bytes:
    """The one encoding a cross-language comparison may be decided on.

    Sorted keys, compact separators, UTF-8. Python's ``==`` calls ``True == 1``
    and ``95.0 == 95`` equal; a JSON contract that has to distinguish a boolean
    from a number cannot be decided by that operator, so the verdict comes from
    these bytes instead.

    Non-finite floats are refused rather than encoded: ``json.dumps`` would write
    ``NaN``/``Infinity``, which is not JSON and which the Rust side cannot read,
    so a hash over those bytes would not describe anything comparable.
    """
    ensure_finite(value)
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


def write_text_lf(path: Path, text: str) -> None:
    """Write exactly ``text`` with ``\\n`` line endings on every platform.

    Contract artifacts are hashed as *bytes* — ``contracts/differential/manifest.json``
    records those hashes — so a Windows text-mode write that turns ``\\n`` into
    ``\\r\\n`` would make the same golden hash differently per checkout. This is the
    single writer every contract-producing tool uses for that reason.
    """
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def _is_tolerance_float(value: Any) -> bool:
    """A JSON **float**: never a boolean, never an integer, never non-finite.

    ``int`` is deliberately excluded even though it is a JSON number. ``1`` and
    ``1.0`` are the same JSON number but *different* report values here (the
    comparison is decided by canonical bytes, where ``1`` and ``1.0`` differ), and
    a width the rule functions answer is always a float. Accepting an integer
    would let a golden that spelled a width as ``54`` be forgiven against an
    actual ``53.9999999995`` — a difference of 5e-10 that no tolerance was meant
    to cover, because the two sides are not the same kind of value at all.
    """
    return type(value) is float and math.isfinite(value)


def _normalized_math_result(row: Any, expected: Any) -> Any:
    """One result row, with the width tolerance applied to its raw ``value`` only.

    The substitution happens **only** when all of these hold, i.e. only for the
    one quantity 621A gives a tolerance to:

    * both sides are objects and both state ``operation: required_width_mil`` —
      a spacing row never gets a tolerance, and it is the operation, not the
      position in the array, that decides;
    * both state the same ``queryId``, so the tolerance can never move one
      query's value onto another's row;
    * both ``value`` fields are JSON **floats** (:func:`_is_tolerance_float`: a
      boolean is not a number, an integer is not the same value as a float here,
      and a non-finite one is not JSON) and their absolute difference is at most
      :data:`MATH_VALUE_TOLERANCE`.

    Everything else — ``displayMil``, ``queryId``, ``operation``, the schema, the
    order of the rows, a ``null`` value, and every spacing value — is left
    exactly as the runner reported it, so canonical bytes still decide it.
    """
    if not isinstance(row, dict) or not isinstance(expected, dict):
        return row
    if (
        row.get("operation") != MATH_WIDTH_OPERATION
        or expected.get("operation") != MATH_WIDTH_OPERATION
        or row.get("queryId") != expected.get("queryId")
    ):
        return row
    if "value" not in row or "value" not in expected:
        return row
    actual_value = row["value"]
    expected_value = expected["value"]
    if not (_is_tolerance_float(actual_value) and _is_tolerance_float(expected_value)):
        return row
    if abs(actual_value - expected_value) > MATH_VALUE_TOLERANCE:
        return row
    return {**row, "value": expected_value}


def normalize_math_actual(actual: Any, expected: Any) -> Any:
    """``actual`` with the one tolerance-bearing number replaced by ``expected``'s.

    Returns a **new** document; the caller's report is not modified. ``expected``
    is never rewritten (it is the golden), and a row that falls outside the
    tolerance keeps its own value, so the canonical-byte comparison that follows
    still fails on it — the tolerance can forgive a last-bit difference in a
    conductor width, never a different answer.

    The comparison this enables is the *only* one the two runners are compared
    by, and :func:`_normalized` re-derives each row's verdict with it, so a
    runner that reported ``ok: true`` for a value outside the tolerance is
    refused rather than trusted.
    """
    if not isinstance(actual, dict) or not isinstance(expected, dict):
        raise ValueError(
            "a review-math-sample case must be an object on both sides, got "
            f"{type(actual).__name__} and {type(expected).__name__}"
        )
    results = actual.get("results")
    wanted = expected.get("results")
    if not isinstance(results, list) or not isinstance(wanted, list):
        raise ValueError(
            "a review-math-sample case must state a results array on both sides"
        )
    rows: list[Any] = []
    for index, row in enumerate(results):
        if index >= len(wanted):
            rows.append(row)
            continue
        rows.append(_normalized_math_result(row, wanted[index]))
    return {**actual, "results": rows}


def math_case_ok(actual: Any, expected: Any) -> bool:
    """The verdict for one ``review-math-sample`` row, normalization included."""
    return canonical_bytes(normalize_math_actual(actual, expected)) == canonical_bytes(
        expected
    )


def _normalized(report: dict[str, Any], expected_runner: str) -> dict[str, Any]:
    if report.get("schema") != REPORT_SCHEMA:
        raise ValueError(f"unexpected report schema: {report.get('schema')!r}")
    if report.get("runner") != expected_runner:
        raise ValueError(f"expected runner {expected_runner!r}, got {report.get('runner')!r}")
    if not isinstance(report.get("ok"), bool):
        raise ValueError(
            "differential report ok must be a JSON boolean, got "
            f"{report.get('ok')!r} — a report that cannot state its own verdict "
            "cannot be compared"
        )
    cases = report.get("cases")
    if not isinstance(cases, list):
        raise ValueError("differential report cases must be an array")
    normalized_cases: list[Any] = []
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"differential report cases[{index}] must be an object")
        if not isinstance(case.get("ok"), bool):
            raise ValueError(
                f"differential report cases[{index}].ok must be a JSON boolean, "
                f"got {case.get('ok')!r}"
            )
        kind = case.get("kind")
        if kind is None:
            normalized_cases.append(case)
            continue
        if kind != MATH_KIND:
            # Only the 621A kind is allowed to add a field to a report row; an
            # older row that grew one would be a shape the Rust side cannot have
            # agreed to, and the byte comparison would otherwise call it a match.
            raise ValueError(
                f"differential report cases[{index}].kind = {kind!r} is not {MATH_KIND!r}"
                " — only a review-math-sample row states its kind"
            )
        normalized = normalize_math_actual(case.get("actual"), case.get("expected"))
        supported = math_case_ok(case.get("actual"), case.get("expected"))
        if supported != case["ok"]:
            # 防假绿: the runner's own verdict must be the one this algorithm
            # reaches from the same two documents. A row that says `true` for a
            # value outside the tolerance (or `false` for one inside it) is a
            # report the comparison may not lean on.
            raise ValueError(
                f"differential report cases[{index}] states ok={case['ok']!r} but the "
                f"review-math-sample comparison says {supported!r} — a runner may not "
                "report a verdict its own values do not support"
            )
        normalized_cases.append({**case, "actual": normalized})
    normalized_report = {key: value for key, value in report.items() if key != "runner"}
    normalized_report["cases"] = normalized_cases
    return normalized_report


def compare_reports(
    python_report: dict[str, Any], rust_report: dict[str, Any]
) -> dict[str, Any]:
    """Return a structured verdict plus hashes of the language-neutral reports."""
    python_normalized = _normalized(python_report, "python")
    rust_normalized = _normalized(rust_report, "rust")
    python_cases = len(python_normalized["cases"])
    rust_cases = len(rust_normalized["cases"])
    if python_cases != rust_cases:
        raise ValueError(
            f"the two reports ran different case counts: {python_cases} python vs "
            f"{rust_cases} rust — the comparison would be between different books"
        )
    python_encoded = canonical_bytes(python_normalized)
    rust_encoded = canonical_bytes(rust_normalized)
    return {
        "schema": COMPARISON_SCHEMA,
        "ok": python_encoded == rust_encoded,
        "pythonRunner": python_report["runner"],
        "rustRunner": rust_report["runner"],
        "caseCount": python_cases,
        "pythonNormalizedSha256": hashlib.sha256(python_encoded).hexdigest(),
        "rustNormalizedSha256": hashlib.sha256(rust_encoded).hexdigest(),
        "normalization": (
            "Remove the runner field from both reports. Then, for "
            "review-math-sample rows only, replace an actual required_width_mil "
            "value by the golden's when both are JSON floats within the absolute "
            "tolerance 1e-9 (and re-derive that row's ok with the same rule, "
            "refusing a verdict the values do not support); an integer, a "
            "boolean, a non-finite number, a spacing value, displayMil, the ids, "
            "the order and the schema are never normalized. Both reports are "
            "then compared as canonical JSON (sorted keys, compact separators), "
            "so true and 1, or 1 and 1.0, are different values and ok is true "
            "only when the two encodings are byte-identical."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("python_report", type=Path)
    parser.add_argument("rust_report", type=Path)
    parser.add_argument("--output", type=Path, help="Also write the comparison as JSON.")
    args = parser.parse_args()
    # Same strict loader as the runner: a report carrying a NaN token is refused
    # here instead of being compared (and hashed) as if it were JSON.
    python_report = load_path(args.python_report)
    rust_report = load_path(args.rust_report)
    result = compare_reports(python_report, rust_report)
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        # A text-mode write would turn these LF into CRLF on Windows and make the
        # same comparison hash differently per checkout, so it goes through the
        # one LF writer rather than Path.write_text.
        write_text_lf(args.output, text)
    print(text, end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
