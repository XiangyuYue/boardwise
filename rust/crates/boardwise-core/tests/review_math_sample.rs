//! 621A: the `review-math-sample` kind end to end, through the one process entry
//! point the differential has — `run_cases`.
//!
//! The unit tests in `review_math` own the arithmetic and the refusals; these
//! tests own the wiring: the eleventh kind's schema gate, the arm that projects it,
//! the report row that states its kind, and the one tolerance (a width row's raw
//! value, absolute `1e-9`) reaching the verdict.
//!
//! The case book is written into the system temp directory rather than under
//! `contracts/`, because the published goldens belong to the Python side; what is
//! checked here is that the Rust runner reads a book of this shape and judges it
//! the way `tools/differential_compare.py` does.

use boardwise_core::{CaseResult, run_cases};
use serde_json::{Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};

/// The contract's own worked example (621A sec.3): 3 A external, 1 oz copper.
const THREE_AMP_EXTERNAL: f64 = 53.81831752806748;

/// One call, one directory. The tests in this binary run on parallel threads
/// (Cargo's default), so a directory keyed by name alone is one shared
/// `cases.json`/`input.json` that one test rewrites while another reads it —
/// measured as an EOF while parsing. The counter is the uniquifier; the
/// directories themselves are kept, so a failed run can still be inspected.
static SCRATCH_SEQUENCE: AtomicUsize = AtomicUsize::new(0);

/// A fresh scratch directory under Cargo's own `target/tmp`, unique per call
/// within — and across — test processes.
fn scratch(name: &str) -> PathBuf {
    let sequence = SCRATCH_SEQUENCE.fetch_add(1, Ordering::Relaxed);
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!(
        "review-math-{name}-{}-{sequence}",
        std::process::id()
    ));
    fs::create_dir_all(&path).expect("the scratch directory is creatable");
    path
}

fn sample_input(queries: Value) -> Value {
    json!({
        "schema": "boardwise.review-math-sample/1",
        "name": "synthetic IPC arithmetic",
        "queries": queries,
    })
}

fn width_expected(value: f64) -> Value {
    json!({
        "schema": "boardwise.review-math/1",
        "results": [{
            "queryId": "w1",
            "operation": "required_width_mil",
            "value": value,
            "displayMil": "53.8",
        }],
    })
}

/// One case book with one `review-math-sample` case, judged from a golden.
fn run_one(input: &Value, expected: &Value) -> boardwise_core::DifferentialReport {
    let root = scratch("review-math-sample");
    fs::write(
        root.join("input.json"),
        serde_json::to_string(input).expect("the input serializes"),
    )
    .expect("the input is writable");
    let book = json!({
        "schema": "boardwise.differential-cases/1",
        "cases": [{
            "id": "review-math-sample-probe",
            "kind": "review-math-sample",
            "input": "input.json",
            "expected": expected,
        }],
    });
    fs::write(
        root.join("cases.json"),
        serde_json::to_string(&book).expect("the book serializes"),
    )
    .expect("the book is writable");
    run_cases(&root.join("cases.json"), &root).expect("the case runs")
}

#[test]
fn the_kind_is_projected_gated_and_reported() {
    let input = sample_input(json!([
        {"queryId": "w1", "operation": "required_width_mil", "amps": 3.0},
    ]));
    let report = run_one(&input, &width_expected(THREE_AMP_EXTERNAL));
    assert!(report.ok, "the sample must match its golden: {report:#?}");
    assert_eq!(report.cases.len(), 1);
    let row = &report.cases[0];
    assert_eq!(row.kind.as_deref(), Some("review-math-sample"));
    // The report row states the kind under the name the Python runner writes.
    let rendered = serde_json::to_value(row).expect("the row serializes");
    assert_eq!(rendered["kind"], "review-math-sample");
    assert_eq!(row.actual["schema"], "boardwise.review-math/1");
    assert_eq!(row.actual["results"][0]["displayMil"], "53.8");
    assert_eq!(row.actual["results"][0]["operation"], "required_width_mil");
    // `actual` states what was computed, never the normalized copy.
    let computed = row.actual["results"][0]["value"]
        .as_f64()
        .expect("the width is a number");
    assert!((computed - THREE_AMP_EXTERNAL).abs() <= 1e-9);
}

#[test]
fn the_width_tolerance_decides_the_verdict_and_nothing_else_does() {
    let input = sample_input(json!([
        {"queryId": "w1", "operation": "required_width_mil", "amps": 3.0},
    ]));
    // Inside 1e-9: green, because that one raw number is the only tolerated field.
    let inside = run_one(&input, &width_expected(THREE_AMP_EXTERNAL + 4e-10));
    assert!(inside.ok, "1e-9 is allowed: {inside:#?}");
    // Outside it: red.
    let outside = run_one(&input, &width_expected(THREE_AMP_EXTERNAL + 4e-9));
    assert!(!outside.ok, "past 1e-9 the verdict must be red");
    // The display string is not tolerated, even with a width inside the window.
    let mut display = width_expected(THREE_AMP_EXTERNAL);
    display["results"][0]["displayMil"] = json!("53.9");
    let wrong_display = run_one(&input, &display);
    assert!(!wrong_display.ok, "displayMil is compared exactly");
    // Nor is a spacing value: the operation decides, not the position.
    let spacing_input = sample_input(json!([
        {"queryId": "s1", "operation": "required_spacing_mil", "differentialVolts": 500.0},
    ]));
    let spacing_expected = json!({
        "schema": "boardwise.review-math/1",
        "results": [{
            "queryId": "s1",
            "operation": "required_spacing_mil",
            "value": 100.0 + 4e-10,
            "displayMil": "100.0",
        }],
    });
    let spacing = run_one(&spacing_input, &spacing_expected);
    assert!(!spacing.ok, "a spacing value gets no tolerance");
}

#[test]
fn the_schema_gate_is_the_eleventh_kind() {
    // A batch that states no name is refused by the contract's own schema, before
    // the projection ever reads a query.
    let root = scratch("review-math-gate");
    fs::write(
        root.join("input.json"),
        serde_json::to_string(&json!({
            "schema": "boardwise.review-math-sample/1",
            "queries": [],
        }))
        .expect("the input serializes"),
    )
    .expect("the input is writable");
    let book = json!({
        "schema": "boardwise.differential-cases/1",
        "cases": [{
            "id": "review-math-nameless",
            "kind": "review-math-sample",
            "input": "input.json",
            "expected": json!({"schema": "boardwise.review-math/1", "results": []}),
        }],
    });
    fs::write(
        root.join("cases.json"),
        serde_json::to_string(&book).expect("the book serializes"),
    )
    .expect("the book is writable");
    let error =
        run_cases(&root.join("cases.json"), &root).expect_err("a nameless batch is refused");
    let message = error.to_string();
    // The 11th kind resolved to its own schema file (an unregistered kind would
    // say "unknown differential case kind"), and that schema is what refused it.
    assert!(
        !message.contains("unknown differential case kind"),
        "{message}"
    );
    assert!(message.contains("required key \"name\""), "{message}");
}

#[test]
fn the_projection_refuses_a_field_the_operation_does_not_take() {
    // The schema cannot state the union (its own description says so), so the
    // runner refuses it by name: this is the gate that keeps a spacing field out
    // of a width query.
    let error = boardwise_core::review_math::project_batch(&sample_input(json!([
        {
            "queryId": "w1",
            "operation": "required_width_mil",
            "amps": 3.0,
            "differentialVolts": 500.0,
        },
    ])))
    .expect_err("a mixed query is refused");
    assert!(error.to_string().contains("differentialVolts"), "{error}");
}

/// A round trip through the report shape, so a consumer that reads `kind` can:
/// the field is optional and the row keeps its four fields when it is absent.
#[test]
fn an_old_row_still_serializes_without_a_kind() {
    let plain = CaseResult {
        id: "old".to_owned(),
        kind: None,
        ok: true,
        actual: json!({"a": 1}),
        expected: json!({"a": 1}),
    };
    let rendered = serde_json::to_value(&plain).expect("the row serializes");
    assert!(rendered.get("kind").is_none(), "{rendered}");
}
