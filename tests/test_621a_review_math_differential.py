"""621A: the ``review-math-sample`` contract, its projection and its one tolerance.

Three things this module pins, in the order the task book states them:

* the input semantics — defaults, the fields each operation takes, unique ids, an
  empty batch, and a refusal *by name* for every malformed request (a boolean
  where a number belongs, a non-positive copper thickness, a non-finite JSON
  number);
* the output shape — one result per query in the input's order, the raw ``value``
  from the rule module's own pure functions, and ``displayMil`` as its one-decimal
  projection;
* the comparison — a **single** 1e-9 absolute tolerance, on the width operation's
  raw ``value`` and nowhere else, plus the rule that a report row may not claim a
  verdict the comparator's own algorithm does not reach.

The last section freezes the fifteen older cases: their ids in order, their input
bytes, and the absence of a ``kind`` field on their report rows.
"""

from __future__ import annotations

import copy
from pathlib import Path
import hashlib
import json

import pytest

from tools.contract_validate import ContractValidationError, assert_valid, load_path
from tools.differential import (
    REVIEW_MATH_SAMPLE_SCHEMA,
    REVIEW_MATH_SCHEMA,
    SCHEMAS,
    _review_math_projection,
    project_case,
    run_cases,
)
from tools.differential_compare import (
    MATH_KIND,
    MATH_VALUE_TOLERANCE,
    canonical_bytes,
    compare_reports,
    math_case_ok,
    normalize_math_actual,
)

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "contracts" / "differential" / "cases.json"
MANIFEST = ROOT / "contracts" / "differential" / "manifest.json"
INPUTS = ROOT / "contracts" / "differential" / "inputs"
SCHEMA_PATH = ROOT / "contracts" / "json" / "review-math-sample-v1.schema.json"
BOUNDARIES = INPUTS / "review-math-boundaries.json"
DISPLAY = INPUTS / "review-math-display-and-defaults.json"
WIDTH = "required_width_mil"
SPACING = "required_spacing_mil"

#: The fifteen case ids of the published book before 621A, in book order. Two rows
#: are appended after them and no earlier row may move, change or gain a field.
OLD_CASE_IDS = (
    "review-report-projection",
    "layout-plan-geometry",
    "compile-result-projection",
    "compile-page-result-projection",
    "lint-result-projection",
    "epru-stream-v3-eof",
    "epru-stream-v4-eof-truncated",
    "symbol-library-v3-zindex",
    "symbol-library-v4-pin-id",
    "device-library-v3-meta",
    "device-library-v4-copies",
    "footprint-library-v3-title",
    "footprint-library-v4-copies",
    "footprint-declared-v3-hit",
    "footprint-declared-v4-empty",
)
#: Their published input bytes, frozen here so a regeneration cannot silently
#: rewrite a golden this batch promised not to touch.
OLD_INPUT_SHA256 = {
    "review-report.json": "325be5553178fb08e47374b7a58f91987523cf073a6eb4f50b7f43c627f838fa",
    "divider-cand1.layout.json": "5241c07f5f0417ea8226720cfbd39f74c813c2a0513635fb1d83cf866f48a233",
    "divider-compile-result.json": "2b91af1b5bdac828b08f5b471a565ad6e37c7734c71e3ea5f8344623733e71c1",
    "page-compile-result.json": "e1b32d0b7b6280f411dc0741d97e4091ec0c4ef60251afbad6e2e4ec8bce42ab",
    "empty-page-lint-result.json": "15cc8a152471395e2354a6de6f5fd1c29bb6e671a7d217f62be887e7082fd465",
    "epru-stream-v3-eof.json": "13e4c8ec9beffc0a70b1cfcd237d82620081e6647fd2bb12d4112fb5a6ac46c1",
    "epru-stream-v4-eof-truncated.json": "b2647d6c445f97ad5c0a64bb15cfea0e2428c8da0b00873085a386a904c2bee2",
    "symbol-library-v3-zindex.json": "824c6940dad0629a784952013ede4e454bfb416c49a593737ba589ee759e951d",
    "symbol-library-v4-pin-id.json": "2c22270ea308c8f9bc2c5a2e5175edbc6360aa8c3649a194c4ef68bea42fd5ea",
    "device-library-v3-meta.json": "ee08146e8d070c54142f1df2936901d236243819e8b415d7ba167d02f7a4ecc1",
    "device-library-v4-copies.json": "e77c0fb87068cde8163e700f387c7e516e74d8914136585e3ee6c8c52bd57992",
    "footprint-library-v3-title.json": "5048efbb96d84a4278f674bdc62b43a5142d62a8baa42798b6c78ed979a0d09b",
    "footprint-library-v4-copies.json": "d754361b7d4e50a74770b45fcef775d43a3c6cffeaa235999633f6e38802e8d2",
    "footprint-declared-v3-hit.json": "c276354da844c488df2db7e5d84d4cf5eabfa835df910d28e59e9fac184917fd",
    "footprint-declared-v4-empty.json": "0d56b511ceb2498973f65894ab2758e9b385711bceb78b7d614f3628e648518a",
}


def _payload(queries: list, name: str = "probe") -> dict:
    return {"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": name, "queries": queries}


def _values(payload: dict) -> list:
    return [row["value"] for row in _review_math_projection(payload)["results"]]


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the arithmetic: the rule module's own answers, pinned as numbers
# ---------------------------------------------------------------------------


def test_width_and_spacing_answers_are_the_published_ipc_numbers() -> None:
    """Re-derivable by hand, so the projection cannot drift behind a private copy.

    ``A = (I / (k·ΔT^0.44))^(1/0.725)``, ``width = A / thickness`` with
    ``k = 0.048`` external / ``0.024`` internal, ``ΔT = 10``, ``1 oz = 1.378``.
    """
    projection = _review_math_projection(_payload([
        {"queryId": "w", "operation": WIDTH, "amps": 3.0},
        {"queryId": "wi", "operation": WIDTH, "amps": 3.0, "inner": True},
        {"queryId": "w0", "operation": WIDTH, "amps": 0.0},
        {"queryId": "s4", "operation": SPACING, "differentialVolts": 12.0},
        {"queryId": "s24", "operation": SPACING, "differentialVolts": 31.0},
        {"queryId": "s50", "operation": SPACING, "differentialVolts": 151.0},
        {"queryId": "s100", "operation": SPACING, "differentialVolts": 500.0},
        {"queryId": "s501", "operation": SPACING, "differentialVolts": 501.0},
        {"queryId": "snull", "operation": SPACING, "differentialVolts": 1000.5},
    ]))
    assert projection["schema"] == REVIEW_MATH_SCHEMA
    assert [row["value"] for row in projection["results"]] == [
        53.81831752806748,
        140.0051153776043,
        0.0,
        4.0,
        24.0,
        50.0,
        100.0,
        100.19685039370079,
        None,
    ]


def test_defaults_are_the_outer_layer_and_one_ounce_of_copper() -> None:
    """``inner`` defaults to ``false`` and ``thicknessMil`` to 1.378 — stated once."""
    omitted = _values(_payload([{"queryId": "a", "operation": WIDTH, "amps": 3.0}]))
    explicit = _values(_payload([
        {"queryId": "a", "operation": WIDTH, "amps": 3.0, "inner": False, "thicknessMil": 1.378}
    ]))
    assert omitted == explicit
    halved = _values(_payload([
        {"queryId": "a", "operation": WIDTH, "amps": 3.0, "thicknessMil": 2.756}
    ]))
    assert halved[0] == pytest.approx(omitted[0] / 2.0, rel=1e-15)


def test_an_empty_batch_is_legal_and_projects_no_results() -> None:
    assert _review_math_projection(_payload([])) == {
        "schema": REVIEW_MATH_SCHEMA,
        "results": [],
    }


def test_results_keep_the_batch_order_and_its_ids() -> None:
    projection = _review_math_projection(_payload([
        {"queryId": "s-first", "operation": SPACING, "differentialVolts": 500.0},
        {"queryId": "w-second", "operation": WIDTH, "amps": 1.0},
        {"queryId": "s-third", "operation": SPACING, "differentialVolts": 1000.5},
    ]))
    assert [row["queryId"] for row in projection["results"]] == [
        "s-first", "w-second", "s-third",
    ]
    assert [row["operation"] for row in projection["results"]] == [SPACING, WIDTH, SPACING]


def test_query_ids_are_case_sensitive() -> None:
    projection = _review_math_projection(_payload([
        {"queryId": "w1", "operation": WIDTH, "amps": 1.0},
        {"queryId": "W1", "operation": WIDTH, "amps": 1.0},
    ]))
    assert [row["queryId"] for row in projection["results"]] == ["w1", "W1"]


# ---------------------------------------------------------------------------
# the display projection: one decimal place, and null follows its value
# ---------------------------------------------------------------------------


def test_display_is_one_decimal_and_null_follows_a_null_value() -> None:
    projection = _review_math_projection(_payload([
        {"queryId": "a", "operation": WIDTH, "amps": 3.0},
        {"queryId": "b", "operation": WIDTH, "amps": 3.0, "inner": True},
        {"queryId": "c", "operation": SPACING, "differentialVolts": 501.0},
        {"queryId": "d", "operation": WIDTH, "amps": 0.01},
        {"queryId": "e", "operation": SPACING, "differentialVolts": 1000.5},
        {"queryId": "f", "operation": WIDTH, "amps": 0.0},
    ]))
    assert [row["displayMil"] for row in projection["results"]] == [
        "53.8", "140.0", "100.2", "0.0", None, "0.0",
    ]
    assert projection["results"][0]["value"] == 53.81831752806748
    assert projection["results"][3]["value"] > 0.0, "a small positive value is not zero"


# ---------------------------------------------------------------------------
# request failures: each one names the field it is about
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("query", "needle"),
    [
        ({"queryId": "q", "operation": WIDTH}, "amps"),
        ({"queryId": "q", "operation": SPACING}, "differentialVolts"),
        ({"queryId": "q", "operation": "required_clearance_mil"}, "required_clearance_mil"),
        ({"queryId": "", "operation": WIDTH, "amps": 1.0}, "queryId"),
        ({"operation": WIDTH, "amps": 1.0}, "queryId"),
        ({"queryId": "q", "operation": WIDTH, "amps": True}, "amps"),
        ({"queryId": "q", "operation": SPACING, "differentialVolts": False}, "differentialVolts"),
        ({"queryId": "q", "operation": WIDTH, "amps": 1.0, "inner": 1}, "inner"),
        ({"queryId": "q", "operation": WIDTH, "amps": 1.0, "thicknessMil": 0.0}, "thicknessMil"),
        ({"queryId": "q", "operation": WIDTH, "amps": 1.0, "thicknessMil": -1.378}, "thicknessMil"),
        ({"queryId": "q", "operation": WIDTH, "amps": 1.0, "thicknessMil": True}, "thicknessMil"),
        # a field belonging to the *other* operation is refused, never defaulted
        ({"queryId": "q", "operation": WIDTH, "amps": 1.0, "differentialVolts": 24.0}, "differentialVolts"),
        ({"queryId": "q", "operation": SPACING, "differentialVolts": 24.0, "amps": 1.0}, "amps"),
        ({"queryId": "q", "operation": SPACING, "differentialVolts": 24.0, "inner": True}, "inner"),
        ({"queryId": "q", "operation": SPACING, "differentialVolts": 24.0, "thicknessMil": 1.378}, "thicknessMil"),
    ],
)
def test_a_malformed_query_is_refused_by_name(query: dict, needle: str) -> None:
    with pytest.raises(ValueError) as error:
        _review_math_projection(_payload([query]))
    assert needle in str(error.value), str(error.value)


def test_a_repeated_query_id_is_refused() -> None:
    with pytest.raises(ValueError, match="repeats an earlier queryId"):
        _review_math_projection(_payload([
            {"queryId": "w1", "operation": WIDTH, "amps": 1.0},
            {"queryId": "w1", "operation": WIDTH, "amps": 2.0},
        ]))


@pytest.mark.parametrize(
    ("payload", "needle"),
    [
        ({"name": "p", "queries": []}, "schema"),
        ({"schema": "boardwise.review-math-sample/2", "name": "p", "queries": []}, "schema"),
        ({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "queries": []}, "name"),
        ({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": "", "queries": []}, "name"),
        ({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": "p"}, "queries"),
        ({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": "p", "queries": {}}, "queries"),
        ({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": "p", "queries": ["w1"]}, "queries[0]"),
    ],
)
def test_a_malformed_batch_is_refused_by_name(payload: dict, needle: str) -> None:
    with pytest.raises(ValueError) as error:
        _review_math_projection(payload)
    assert needle in str(error.value), str(error.value)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_a_non_finite_query_value_is_refused(value: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        _review_math_projection(_payload([
            {"queryId": "q", "operation": WIDTH, "amps": value},
        ]))


@pytest.mark.parametrize("key", ["comment", "queriesName", "expected"])
def test_a_direct_call_refuses_an_unrelated_root_key(key: str) -> None:
    """The projection is a public entry point: a caller that never passed the
    schema gate must not get an unrelated root key accepted."""
    payload = _payload([])
    payload[key] = "not a field any consumer reads"
    with pytest.raises(ValueError) as error:
        _review_math_projection(payload)
    assert key in str(error.value), str(error.value)


@pytest.mark.parametrize("text", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_a_non_finite_json_token_is_refused_before_the_projection(
    tmp_path: Path, text: str
) -> None:
    """``NaN``/``Infinity`` fail the token gate; ``1e999`` parses to ``inf`` and is
    caught by the finite check — either way the document never reaches a query."""
    document = (
        '{"schema": "boardwise.review-math-sample/1", "name": "p", "queries": '
        f'[{{"queryId": "q", "operation": "required_width_mil", "amps": {text}}}]}}'
    )
    path = tmp_path / "probe.json"
    path.write_text(document, encoding="utf-8")
    with pytest.raises(ContractValidationError, match="finite|non-finite"):
        load_path(path)


# ---------------------------------------------------------------------------
# the schema: what the shape gate itself refuses
# ---------------------------------------------------------------------------


def test_the_schema_gates_the_shape_and_the_kind_list() -> None:
    schema = load_path(SCHEMA_PATH)
    assert_valid(_payload([{"queryId": "q", "operation": WIDTH, "amps": 1.0}]), schema)
    assert SCHEMAS[MATH_KIND] == "review-math-sample-v1.schema.json"
    for bad, needle in [
        ({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": "p"}, "queries"),
        ({"schema": "other/1", "name": "p", "queries": []}, "const"),
        ({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": "p", "queries": [], "extra": 1}, "additional"),
        (_payload([{"queryId": "q", "operation": "nope"}]), "enum"),
        (_payload([{"queryId": "q", "operation": WIDTH, "amps": True}]), "number"),
        (_payload([{"queryId": "", "operation": WIDTH, "amps": 1.0}]), "minLength"),
        (_payload([{"queryId": "q"}]), "operation"),
        (_payload([{"queryId": "q", "operation": WIDTH, "amps": 1.0, "unknown": 1}]), "additional"),
    ]:
        with pytest.raises(ContractValidationError) as error:
            assert_valid(bad, schema)
        assert needle in str(error.value), (needle, str(error.value))


# ---------------------------------------------------------------------------
# the one tolerance: 1e-9 absolute, on a width's raw value, and nowhere else
# ---------------------------------------------------------------------------


def _math_case(value: float, operation: str = WIDTH, display: str = "53.8") -> dict:
    return {
        "schema": REVIEW_MATH_SCHEMA,
        "results": [{
            "queryId": "q",
            "operation": operation,
            "value": value,
            "displayMil": display,
        }],
    }


def test_the_width_value_may_differ_by_one_part_in_a_billion() -> None:
    expected = _math_case(53.81831752806748)
    within = _math_case(53.81831752806748 + 5e-10)
    assert math_case_ok(within, expected) is True
    assert canonical_bytes(normalize_math_actual(within, expected)) == canonical_bytes(expected)


def test_the_tolerance_is_inclusive_at_exactly_one_part_in_a_billion() -> None:
    """``<=``, not ``<``: a difference of exactly ``1e-9`` is still accepted.

    The pair is chosen so the subtraction is exact (``1e-9`` against ``0.0``);
    picking two large values would make the boundary itself a rounding question.
    """
    expected = _math_case(0.0, display="0.0")
    boundary = _math_case(MATH_VALUE_TOLERANCE, display="0.0")
    assert math_case_ok(boundary, expected) is True


def test_a_difference_past_the_tolerance_is_still_a_difference() -> None:
    expected = _math_case(53.81831752806748)
    beyond = _math_case(53.81831752806748 + 2e-9)
    assert math_case_ok(beyond, expected) is False
    # the row keeps its own value: the tolerance forgives nothing it did not accept
    assert normalize_math_actual(beyond, expected)["results"][0]["value"] == (
        beyond["results"][0]["value"]
    )


def test_spacing_never_gets_the_tolerance() -> None:
    """A spacing answer is a table lookup or one division — exact on both sides."""
    expected = _math_case(100.0, operation=SPACING, display="100.0")
    same_minus_epsilon = _math_case(100.0 - 1e-12, operation=SPACING, display="100.0")
    assert math_case_ok(same_minus_epsilon, expected) is False


def test_the_tolerance_covers_the_raw_value_and_nothing_else() -> None:
    expected = _math_case(53.81831752806748, display="53.8")
    # displayMil is compared exactly even when the value is inside the tolerance
    wrong_display = _math_case(53.81831752806748 + 5e-10, display="53.9")
    assert math_case_ok(wrong_display, expected) is False
    # a different queryId, operation, order or value type is not "close"
    other_id = _math_case(53.81831752806748)
    other_id["results"][0]["queryId"] = "other"
    assert math_case_ok(other_id, expected) is False
    other_operation = _math_case(53.81831752806748, operation=SPACING, display="53.8")
    assert math_case_ok(other_operation, expected) is False


def test_null_and_a_number_are_never_interchangeable() -> None:
    expected = _math_case(100.19685039370079, operation=SPACING, display="100.2")
    null_value = _math_case(None, operation=SPACING, display=None)
    assert math_case_ok(null_value, expected) is False


def test_an_integer_value_is_never_normalized_onto_a_float() -> None:
    """``54`` and ``53.9999999995`` are 5e-10 apart and still not the same value.

    The tolerance is about two implementations of one float expression, so it
    only ever applies to floats: an integer is a different value in canonical
    bytes, and treating it as "close" would forgive a golden that stated a width
    as a whole number.
    """
    expected = _math_case(53.9999999995, display="54.0")
    integer_actual = _math_case(54, display="54.0")
    assert math_case_ok(integer_actual, expected) is False
    assert normalize_math_actual(integer_actual, expected)["results"][0]["value"] == 54


def test_a_float_value_is_never_normalized_onto_an_integer_golden() -> None:
    """The other direction: the golden is the one spelling an integer."""
    expected = _math_case(54, display="54.0")
    float_actual = _math_case(53.9999999995, display="54.0")
    assert math_case_ok(float_actual, expected) is False
    assert normalize_math_actual(float_actual, expected)["results"][0]["value"] == (
        53.9999999995
    )


def test_a_boolean_is_not_a_number_here_either() -> None:
    expected = _math_case(1.0)
    boolean = _math_case(True, display="1.0")
    assert math_case_ok(boolean, expected) is False


def test_normalization_copies_and_never_rewrites_its_input() -> None:
    expected = _math_case(53.81831752806748)
    actual = _math_case(53.81831752806748 + 5e-10)
    before = copy.deepcopy(actual)
    normalize_math_actual(actual, expected)
    assert actual == before


def test_a_missing_results_array_is_refused_rather_than_tolerated() -> None:
    with pytest.raises(ValueError, match="results"):
        normalize_math_actual({"schema": REVIEW_MATH_SCHEMA}, _math_case(1.0))


# ---------------------------------------------------------------------------
# the runner and the comparator agree, and neither can fake a verdict
# ---------------------------------------------------------------------------


def test_the_repository_book_runs_seventeen_cases_and_only_the_new_rows_state_a_kind() -> None:
    report = run_cases(CASES, ROOT)
    assert report["ok"] is True
    assert len(report["cases"]) == 17
    assert all(row["ok"] is True for row in report["cases"])
    for row in report["cases"][:15]:
        assert "kind" not in row, row["id"]
    for row in report["cases"][15:]:
        assert row["kind"] == MATH_KIND


def test_the_case_book_only_appends_the_two_declared_math_cases() -> None:
    book = _json(CASES)
    assert [case["id"] for case in book["cases"]] == [
        *OLD_CASE_IDS,
        "review-math-boundaries",
        "review-math-display-and-defaults",
    ]
    assert [case["kind"] for case in book["cases"][15:]] == [MATH_KIND, MATH_KIND]
    assert [case["input"] for case in book["cases"][15:]] == [
        "contracts/differential/inputs/review-math-boundaries.json",
        "contracts/differential/inputs/review-math-display-and-defaults.json",
    ]


def test_the_fifteen_older_inputs_are_byte_identical() -> None:
    book = _json(CASES)
    assert [Path(case["input"]).name for case in book["cases"][:15]] == list(OLD_INPUT_SHA256)
    for name, expected in OLD_INPUT_SHA256.items():
        raw = (INPUTS / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected, name


def test_the_two_declared_inputs_validate_against_the_new_schema() -> None:
    schema = load_path(SCHEMA_PATH)
    for path in (BOUNDARIES, DISPLAY):
        payload = load_path(path)
        assert_valid(payload, schema)
        assert payload["schema"] == REVIEW_MATH_SAMPLE_SCHEMA
        assert payload["name"]
        assert payload["queries"]


def test_the_declared_inputs_are_the_declaration_and_not_a_second_copy() -> None:
    """The published input is the declared queries, sanitized and nothing else."""
    declared = _json(ROOT / "contracts" / "differential" / "sources" / "review-math-samples.json")
    for entry in declared["samples"]:
        published = load_path(INPUTS / entry["input"])
        assert published == {
            "schema": REVIEW_MATH_SAMPLE_SCHEMA,
            "name": entry["name"],
            "queries": entry["queries"],
        }


def test_the_manifest_pins_the_new_source_schema_and_the_two_inputs() -> None:
    manifest = _json(MANIFEST)
    source = "contracts/differential/sources/review-math-samples.json"
    schema = "contracts/json/review-math-sample-v1.schema.json"
    assert manifest["sources"][source] == hashlib.sha256((ROOT / source).read_bytes()).hexdigest()
    assert manifest["schemas"][schema] == hashlib.sha256((ROOT / schema).read_bytes()).hexdigest()
    for path in (BOUNDARIES, DISPLAY):
        relative = path.relative_to(ROOT).as_posix()
        assert manifest["inputs"][relative] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert any("review-math-samples.json" in line for line in manifest["producers"])


def _book_of(*cases: dict) -> dict:
    return {"schema": "boardwise.differential-cases/1", "cases": list(cases)}


def _math_case_row(perturbation: float) -> dict:
    """One case-book row whose *golden* width value is moved by ``perturbation``.

    The actual value is never written here: the runner derives it from the input,
    which is the whole point — a golden that has drifted is the thing the
    tolerance is asked about.
    """
    case = next(
        case for case in _json(CASES)["cases"] if case["id"] == "review-math-display-and-defaults"
    )
    expected = copy.deepcopy(case["expected"])
    expected["results"][0]["value"] += perturbation
    return {"id": case["id"], "kind": MATH_KIND, "input": case["input"], "expected": expected}


def test_the_runner_accepts_a_width_inside_the_tolerance(tmp_path: Path) -> None:
    case = _math_case_row(5e-10)
    book = tmp_path / "cases.json"
    book.write_text(json.dumps(_book_of(case)), encoding="utf-8")
    report = run_cases(book, ROOT, runner="rust")
    assert report["ok"] is True
    assert report["cases"][0]["ok"] is True


def test_the_runner_refuses_a_width_past_the_tolerance(tmp_path: Path) -> None:
    case = _math_case_row(1e-6)
    book = tmp_path / "cases.json"
    book.write_text(json.dumps(_book_of(case)), encoding="utf-8")
    report = run_cases(book, ROOT, runner="rust")
    assert report["ok"] is False
    assert report["cases"][0]["ok"] is False


def test_the_comparator_normalizes_the_same_tolerance_on_both_sides() -> None:
    python_report = run_cases(CASES, ROOT)
    rust_report = copy.deepcopy(python_report)
    rust_report["runner"] = "rust"
    for row in rust_report["cases"]:
        if row.get("kind") != MATH_KIND:
            continue
        for result in row["actual"]["results"]:
            if result["operation"] == WIDTH:
                result["value"] -= 5e-10
    comparison = compare_reports(python_report, rust_report)
    assert comparison["ok"] is True
    assert comparison["pythonNormalizedSha256"] == comparison["rustNormalizedSha256"]


def test_the_comparator_refuses_a_row_whose_ok_its_values_do_not_support() -> None:
    python_report = run_cases(CASES, ROOT)
    rust_report = copy.deepcopy(python_report)
    rust_report["runner"] = "rust"
    row = rust_report["cases"][-1]
    row["actual"]["results"][0]["value"] += 1e-6
    assert row["ok"] is True, "the runner's claim is the stale one on purpose"
    with pytest.raises(ValueError, match="may not report a verdict"):
        compare_reports(python_report, rust_report)


def test_the_comparator_refuses_a_false_mismatch_claim_inside_the_tolerance() -> None:
    python_report = run_cases(CASES, ROOT)
    rust_report = copy.deepcopy(python_report)
    rust_report["runner"] = "rust"
    row = rust_report["cases"][-1]
    row["actual"]["results"][0]["value"] += 5e-10
    row["ok"] = False
    with pytest.raises(ValueError, match="may not report a verdict"):
        compare_reports(python_report, rust_report)


def test_the_comparator_refuses_a_kind_on_an_older_row() -> None:
    python_report = run_cases(CASES, ROOT)
    rust_report = copy.deepcopy(python_report)
    rust_report["runner"] = "rust"
    python_report["cases"][0]["kind"] = "review-report-projection"
    with pytest.raises(ValueError, match="only a review-math-sample row"):
        compare_reports(python_report, rust_report)


def test_the_comparison_states_both_normalizations_and_nothing_more() -> None:
    report = run_cases(CASES, ROOT)
    rust_report = copy.deepcopy(report)
    rust_report["runner"] = "rust"
    text = compare_reports(report, rust_report)["normalization"]
    assert "runner" in text
    assert "review-math-sample" in text and "required_width_mil" in text
    assert "1e-9" in text and "ok" in text


def test_the_projection_of_a_case_book_row_reads_the_published_input() -> None:
    case = next(case for case in _json(CASES)["cases"] if case["id"] == "review-math-boundaries")
    actual = project_case(case, ROOT)
    assert canonical_bytes(actual) == canonical_bytes(case["expected"])
