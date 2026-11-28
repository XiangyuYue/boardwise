//! CLI process contract for `review-math` (621B): the production arithmetic
//! surface.
//!
//! Every assertion here is about a **real process** — bytes in on stdin, bytes
//! out on stdout, exit code, and which stream carries what. The unit tests in
//! `boardwise_core::review_math` own the arithmetic and the field refusals; these
//! own the process boundary: the body is the only input (no case book, no schema
//! file, no current directory), success is exit 0 with nothing on stderr, and a
//! refusal is stdout-empty plus one `boardwise.cli-result/1` envelope naming the
//! command, while a bad *invocation* stays plain usage text.
//!
//! The cwd-independence test is the one that would catch a reintroduced schema
//! read: it runs the same batch from an empty directory and requires the same
//! bytes back.

use serde_json::{Value, json};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

const LIMIT: usize = 4 * 1024 * 1024;

fn command(arguments: &[&str], directory: Option<&Path>) -> Command {
    let mut command = Command::new(env!("CARGO_BIN_EXE_boardwise-cli"));
    command.args(arguments);
    if let Some(directory) = directory {
        command.current_dir(directory);
    }
    command
}

/// Run the CLI with `stdin` as its whole body.
///
/// A body past the ceiling makes the child exit before reading all of it, so a
/// failed write (the pipe closed under us) is expected and ignored; the exit
/// code and stderr are what the test reads.
fn run_with_stdin(arguments: &[&str], stdin: &[u8], directory: Option<&Path>) -> Output {
    let mut child = command(arguments, directory)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .expect("the CLI process starts");
    {
        let mut sink = child.stdin.take().expect("stdin is piped");
        let _ = sink.write_all(stdin);
    }
    child.wait_with_output().expect("the CLI process finishes")
}

fn run_text(arguments: &[&str], stdin: &str) -> Output {
    run_with_stdin(arguments, stdin.as_bytes(), None)
}

fn stdout(output: &Output) -> Value {
    serde_json::from_slice(&output.stdout).expect("stdout is one JSON object")
}

fn stderr(output: &Output) -> Value {
    serde_json::from_slice(&output.stderr).expect("stderr is one JSON object")
}

fn assert_refusal(output: &Output) {
    assert_eq!(
        output.status.code(),
        Some(2),
        "a refusal exits 2: {}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(
        output.stdout.is_empty(),
        "a refusal states nothing on stdout: {}",
        String::from_utf8_lossy(&output.stdout)
    );
    let value = stderr(output);
    assert_eq!(value["schema"], "boardwise.cli-result/1");
    assert_eq!(value["command"], "review-math");
    assert_eq!(value["exitCode"], 2);
    assert_eq!(value["error"]["code"], "BAD_REQUEST");
    assert!(value.get("payload").is_none());
}

fn batch(queries: &str) -> String {
    format!(
        r#"{{"schema":"boardwise.review-math-sample/1","name":"pcb-track-ampacity","queries":[{queries}]}}"#
    )
}

/// A directory cargo keeps for integration-test scratch files.
fn scratch(name: &str) -> PathBuf {
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("review-math-cli-{name}"));
    fs::create_dir_all(&path).expect("the scratch directory is creatable");
    path
}

/// The smallest query the contract takes, repeated `count` times: a query-count
/// test must not double as a byte-limit test.
fn many_queries(count: usize) -> String {
    let queries: Vec<String> = (0..count)
        .map(|index| {
            format!(r#"{{"queryId":"q{index}","operation":"required_width_mil","amps":1.0}}"#)
        })
        .collect();
    batch(&queries.join(","))
}

#[test]
fn a_width_spacing_and_null_batch_projects_on_stdout_and_exits_zero() {
    let body = batch(
        r#"{"queryId":"w0-outer","operation":"required_width_mil","amps":3.0,"inner":false,"thicknessMil":1.378},
           {"queryId":"w0-inner","operation":"required_width_mil","amps":3.0,"inner":true},
           {"queryId":"s0","operation":"required_spacing_mil","differentialVolts":500.0},
           {"queryId":"s1","operation":"required_spacing_mil","differentialVolts":1001.0}"#,
    );
    let output = run_text(&["review-math"], &body);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty(), "success writes nothing to stderr");
    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.review-math/1");
    let rows = value["results"].as_array().expect("results is an array");
    assert_eq!(rows.len(), 4);
    let ids: Vec<&str> = rows
        .iter()
        .map(|row| row["queryId"].as_str().expect("queryId"))
        .collect();
    assert_eq!(ids, ["w0-outer", "w0-inner", "s0", "s1"]);
    // 3 A external, 1 oz: the contract's own worked example, and its display.
    let outer = rows[0]["value"].as_f64().expect("value is a float");
    assert!((outer - 53.81831752806748).abs() <= 1e-9, "{outer}");
    assert_eq!(rows[0]["displayMil"], "53.8");
    assert_eq!(rows[1]["displayMil"], "140.0");
    assert_eq!(rows[2]["displayMil"], "100.0");
    // Above the table's ceiling there is no answer, and the display follows it.
    assert_eq!(rows[3]["value"], Value::Null);
    assert_eq!(rows[3]["displayMil"], Value::Null);
}

#[test]
fn the_answer_depends_on_stdin_only_not_on_the_current_directory() {
    let body = batch(
        r#"{"queryId":"w0-outer","operation":"required_width_mil","amps":3.0,"inner":false}"#,
    );
    let from_repository = run_text(&["review-math"], &body);
    assert_eq!(from_repository.status.code(), Some(0));
    // An empty directory: no `contracts/`, no case book, nothing to read.
    let elsewhere = scratch("only-stdin");
    let from_elsewhere = run_with_stdin(&["review-math"], body.as_bytes(), Some(&elsewhere));
    assert_eq!(
        from_elsewhere.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&from_elsewhere.stderr)
    );
    assert_eq!(from_elsewhere.stdout, from_repository.stdout);
    assert!(from_elsewhere.stderr.is_empty());
}

#[test]
fn bad_json_is_a_structured_refusal_and_never_a_partial_answer() {
    for body in [
        "",
        "{",
        "not json at all",
        r#"{"schema":"boardwise.review-math-sample/1""#,
    ] {
        let output = run_text(&["review-math"], body);
        assert_refusal(&output);
    }
}

#[test]
fn schema_and_semantic_refusals_keep_the_envelope() {
    // An unsupported schema tag: this entry point states its own gate, it does
    // not consult a schema file, so the refusal is by name.
    let output = run_text(
        &["review-math"],
        r#"{"schema":"boardwise.review-math-sample/2","name":"n","queries":[]}"#,
    );
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .expect("message")
            .contains("unsupported review-math-sample schema")
    );
    // A query stating a field its operation does not take.
    let output = run_text(
        &["review-math"],
        &batch(
            r#"{"queryId":"w","operation":"required_width_mil","amps":1.0,"differentialVolts":5.0}"#,
        ),
    );
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .expect("message")
            .contains("differentialVolts")
    );
    // An integer where a float is the arithmetic: accepted as a number, so the
    // refusal that matters is a `null` value, which no width answer can be.
    let output = run_text(
        &["review-math"],
        &batch(r#"{"queryId":"w","operation":"required_width_mil","amps":null}"#),
    );
    assert_refusal(&output);
    // A repeated queryId would make the results unreadable per query.
    let output = run_text(
        &["review-math"],
        &batch(
            r#"{"queryId":"w","operation":"required_width_mil","amps":1.0},
               {"queryId":"w","operation":"required_width_mil","amps":2.0}"#,
        ),
    );
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .expect("message")
            .contains("repeats an earlier queryId")
    );
}

#[test]
fn a_non_finite_number_is_refused_by_name() {
    let output = run_text(
        &["review-math"],
        &batch(r#"{"queryId":"w","operation":"required_width_mil","amps":1e999}"#),
    );
    assert_refusal(&output);
    let message = stderr(&output)["error"]["message"]
        .as_str()
        .expect("message")
        .to_owned();
    assert!(message.contains("finite"), "{message}");
}

#[test]
fn arguments_are_usage_errors_and_help_is_plain_text() {
    for arguments in [
        vec!["review-math", "extra"],
        vec!["review-math", "--bogus"],
        vec!["review-math", "-h", "extra"],
    ] {
        let output = run_text(&arguments, "");
        assert_eq!(output.status.code(), Some(2), "{arguments:?}");
        assert!(output.stdout.is_empty(), "{arguments:?}");
        let text = String::from_utf8_lossy(&output.stderr);
        assert!(text.contains("usage:"), "{arguments:?}: {text}");
        assert!(
            !text.contains("boardwise.cli-result/1"),
            "{arguments:?}: a usage error is not the domain envelope"
        );
    }
    for flag in ["-h", "--help"] {
        let output = run_text(&["review-math", flag], "");
        assert_eq!(output.status.code(), Some(0), "{flag}");
        assert!(output.stderr.is_empty(), "{flag}: stderr stays empty");
        let text = String::from_utf8_lossy(&output.stdout);
        assert!(text.contains("usage:"), "{flag}: {text}");
        assert!(text.contains("boardwise.review-math/1"), "{flag}: {text}");
        assert!(
            !text.trim_start().starts_with('{'),
            "help is text, not the structured envelope"
        );
    }
}

#[test]
fn the_query_cap_answers_4096_and_refuses_4097_over_stdin() {
    let body = many_queries(4096);
    assert!(
        body.len() < LIMIT / 4,
        "the byte ceiling must not be what refuses this body: {} bytes",
        body.len()
    );
    let output = run_text(&["review-math"], &body);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(
        stdout(&output)["results"]
            .as_array()
            .expect("results is an array")
            .len(),
        4096
    );

    let body = many_queries(4097);
    assert!(body.len() < LIMIT / 4);
    let output = run_text(&["review-math"], &body);
    assert_refusal(&output);
    let message = stderr(&output)["error"]["message"]
        .as_str()
        .expect("message")
        .to_owned();
    assert!(message.contains("4097"), "{message}");
    assert!(message.contains("4096"), "{message}");
}

#[test]
fn a_body_over_the_limit_is_refused_rather_than_read() {
    // A *valid* batch padded with legal trailing whitespace past the ceiling: if
    // the body were read and parsed, it would be answered, so the refusal can
    // only come from the byte cap.
    let mut body = batch("");
    body.push_str(&" ".repeat(LIMIT + 1 - body.len()));
    assert_eq!(body.len(), LIMIT + 1);
    let output = run_with_stdin(&["review-math"], body.as_bytes(), None);
    assert_refusal(&output);
    let message = stderr(&output)["error"]["message"]
        .as_str()
        .expect("message")
        .to_owned();
    assert!(message.contains("limit"), "{message}");
    assert!(message.contains(&LIMIT.to_string()), "{message}");

    // One byte under the ceiling is read and answered, so the cap is the
    // boundary and not an off-by-one that refuses legal bodies.
    let mut body = batch("");
    body.push_str(&" ".repeat(LIMIT - 1 - body.len()));
    assert_eq!(body.len(), LIMIT - 1);
    let output = run_with_stdin(&["review-math"], body.as_bytes(), None);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(stdout(&output)["results"], json!([]));
}
