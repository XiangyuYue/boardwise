//! CLI process contract for `geometry` (621D): the production measuring surface.
//!
//! Every assertion here is about a **real process** — bytes in on stdin, bytes out
//! on stdout, exit code, and which stream carries what. The unit tests in
//! `boardwise_core::geometry` own the measurements and the field refusals; these
//! own the process boundary: the document is the only input (no case book, no
//! schema file, no current directory), success is exit 0 with nothing on stderr
//! and the `boardwise.review-geometry/1` projection on stdout, and a refusal is
//! stdout-empty plus one `boardwise.cli-result/1` envelope naming the command,
//! while a bad *invocation* stays plain usage text.
//!
//! The cwd-independence test is the one that would catch a reintroduced schema
//! read: it runs the same document from an empty directory and requires the same
//! bytes back.

use serde_json::{Value, json};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

const LIMIT: usize = 64 * 1024 * 1024;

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
/// failed write (the pipe closed under us) is expected and ignored; the exit code
/// and stderr are what the test reads.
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
    assert_eq!(value["command"], "geometry");
    assert_eq!(value["exitCode"], 2);
    assert_eq!(value["error"]["code"], "BAD_REQUEST");
    assert!(value.get("payload").is_none());
}

fn message_of(output: &Output) -> String {
    stderr(output)["error"]["message"]
        .as_str()
        .expect("message")
        .to_owned()
}

fn document(shapes: &str, clearances: &str, connectivities: &str) -> String {
    format!(
        r#"{{"schema":"boardwise.review-geometry/1","name":"pcb-voltage-spacing",
             "shapes":[{shapes}],"clearances":[{clearances}],
             "connectivities":[{connectivities}]}}"#
    )
}

/// A directory cargo keeps for integration-test scratch files.
fn scratch(name: &str) -> PathBuf {
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("geometry-cli-{name}"));
    fs::create_dir_all(&path).expect("the scratch directory is creatable");
    path
}

/// The smallest clearance the contract takes, repeated `count` times: a
/// query-count test must not double as a byte-limit test.
fn many_queries(count: usize) -> String {
    let rows: Vec<String> = (0..count)
        .map(|index| {
            format!(
                r#"{{"queryId":"c{index}","a":[],"b":[],"sameLayerOnly":false,
                     "ignoreWithinComponent":false}}"#
            )
        })
        .collect();
    document("", &rows.join(","), "")
}

const SQUARE_AT_ORIGIN: &str = r#"{"radius":0.0,"layers":[1],"component":"","isPour":false,
    "rings":[[[0.0,0.0],[10.0,0.0],[10.0,10.0],[0.0,10.0]]]}"#;

#[test]
fn a_clearance_and_a_connectivity_document_projects_on_stdout_and_exits_zero() {
    // A pour with a void, a pad in that void, a pad in the pour's solid copper and
    // a track on the other face: the four readings the whole module exists for.
    let pour = r#"{"radius":0.0,"layers":[1],"component":"","isPour":true,
        "rings":[[[0.0,0.0],[100.0,0.0],[100.0,100.0],[0.0,100.0]],
                 [[40.0,40.0],[60.0,40.0],[60.0,60.0],[40.0,60.0]]]}"#;
    let pad_in_void = r#"{"radius":1.0,"layers":[1],"component":"U1","isPour":false,
        "rings":[[[50.0,50.0]]]}"#;
    let pad_in_copper = r#"{"radius":1.0,"layers":[1],"component":"U2","isPour":false,
        "rings":[[[10.0,10.0]]]}"#;
    let track_on_the_other_face = r#"{"radius":1.0,"layers":[2],"component":"","isPour":false,
        "rings":[[[-10.0,50.0],[110.0,50.0]]]}"#;
    let body = document(
        &format!("{pour},{pad_in_void},{pad_in_copper},{track_on_the_other_face}"),
        r#"{"queryId":"void","a":[1],"b":[0],"sameLayerOnly":true,
            "ignoreWithinComponent":false},
           {"queryId":"solid","a":[2],"b":[0],"sameLayerOnly":false,
            "ignoreWithinComponent":false},
           {"queryId":"plan-view","a":[3],"b":[0],"sameLayerOnly":false,
            "ignoreWithinComponent":false},
           {"queryId":"face-only","a":[3],"b":[0],"sameLayerOnly":true,
            "ignoreWithinComponent":false}"#,
        r#"{"queryId":"join","shapes":[0,1,2,3]}"#,
    );
    let output = run_text(&["geometry"], &body);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty(), "success writes nothing to stderr");
    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.review-geometry/1");
    let rows = value["clearances"]
        .as_array()
        .expect("clearances is an array");
    assert_eq!(rows.len(), 4);
    let ids: Vec<&str> = rows
        .iter()
        .map(|row| row["queryId"].as_str().expect("queryId"))
        .collect();
    assert_eq!(ids, ["void", "solid", "plan-view", "face-only"]);
    // A pad in the void is 10 mil from the void's edge, minus its own half width.
    assert_eq!(
        (rows[0]["a"].as_u64(), rows[0]["b"].as_u64()),
        (Some(1), Some(0))
    );
    let void = rows[0]["distance"].as_f64().expect("void distance");
    assert!((void - 9.0).abs() <= 1e-9, "{void}");
    // A pad wholly inside the pour's solid copper is unmeasurable: three nulls.
    assert_eq!(
        rows[1],
        json!({"queryId": "solid", "a": null, "b": null, "distance": null})
    );
    // The other face crosses the pour in plan view: 0 is a projection, not a short.
    assert_eq!(rows[2]["distance"].as_f64(), Some(0.0));
    // Same-layer-only has no pair at all for that query.
    assert_eq!(
        rows[3],
        json!({"queryId": "face-only", "a": null, "b": null, "distance": null})
    );
    // Connectivity: the pour joins the pad in its solid copper (containment), and
    // neither the pad in the void (9 mil of void copper away) nor the track on the
    // other face (no shared layer) is one piece of copper with it.
    assert_eq!(
        value["connectivities"],
        json!([{"queryId": "join", "touching": [[0, 2]]}])
    );
}

#[test]
fn the_answer_depends_on_stdin_only_not_on_the_current_directory() {
    let body = document(
        &format!("{SQUARE_AT_ORIGIN},{SQUARE_AT_ORIGIN}"),
        r#"{"queryId":"c0","a":[0],"b":[1],"sameLayerOnly":false,
            "ignoreWithinComponent":false}"#,
        "",
    );
    let from_repository = run_text(&["geometry"], &body);
    assert_eq!(from_repository.status.code(), Some(0));
    // An empty directory: no `contracts/`, no schema file, nothing to read.
    let elsewhere = scratch("only-stdin");
    let from_elsewhere = run_with_stdin(&["geometry"], body.as_bytes(), Some(&elsewhere));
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
fn bad_json_and_bad_documents_are_structured_refusals() {
    for body in [
        String::new(),
        "{".to_owned(),
        "not json at all".to_owned(),
        r#"{"schema":"boardwise.review-geometry/1""#.to_owned(),
    ] {
        assert_refusal(&run_text(&["geometry"], &body));
    }
    // An unsupported schema tag: the gate is stated by this surface, by name.
    let output = run_text(
        &["geometry"],
        &document("", "", "").replace("review-geometry/1", "review-geometry/2"),
    );
    assert_refusal(&output);
    assert!(message_of(&output).contains("unsupported review-geometry schema"));
    // A per-shape field of the wrong type.
    let output = run_text(
        &["geometry"],
        &document(
            r#"{"radius":"wide","layers":[1],"component":"","isPour":false,"rings":[]}"#,
            "",
            "",
        ),
    );
    assert_refusal(&output);
    assert!(message_of(&output).contains("radius"));
}

#[test]
fn indices_types_uniqueness_and_finiteness_are_refused_by_name() {
    let shapes = format!("{SQUARE_AT_ORIGIN},{SQUARE_AT_ORIGIN}");
    let cases = [
        (
            document(
                &shapes,
                r#"{"queryId":"c0","a":[0],"b":[9],"sameLayerOnly":false,
                    "ignoreWithinComponent":false}"#,
                "",
            ),
            "shape index 9",
        ),
        (
            document(
                &shapes,
                r#"{"queryId":"c0","a":[0],"b":[1],"sameLayerOnly":true,
                    "ignoreWithinComponent":false}"#,
                r#"{"queryId":"c0","shapes":[0,1]}"#,
            ),
            "repeats an earlier queryId",
        ),
        (
            document(
                r#"{"radius":1e999,"layers":[1],"component":"","isPour":false,"rings":[]}"#,
                "",
                "",
            ),
            "finite",
        ),
        (
            document(
                &shapes,
                r#"{"queryId":"c0","a":[0],"b":[1],"sameLayerOnly":false,
                    "ignoreWithinComponent":false,"extra":true}"#,
                "",
            ),
            "extra \"extra\"",
        ),
    ];
    for (body, needle) in cases {
        let output = run_text(&["geometry"], &body);
        assert_refusal(&output);
        let message = message_of(&output);
        assert!(
            message.contains(needle),
            "{message} did not name {needle:?}"
        );
    }
}

#[test]
fn an_empty_document_projects_two_empty_arrays_on_stdout() {
    let output = run_text(&["geometry"], &document("", "", ""));
    assert_eq!(output.status.code(), Some(0));
    assert!(output.stderr.is_empty());
    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.review-geometry/1");
    assert_eq!(value["clearances"], json!([]));
    assert_eq!(value["connectivities"], json!([]));
}

#[test]
fn arguments_are_usage_errors_and_help_is_plain_text() {
    for arguments in [
        vec!["geometry", "extra"],
        vec!["geometry", "--bogus"],
        vec!["geometry", "-h", "extra"],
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
        let output = run_text(&["geometry", flag], "");
        assert_eq!(output.status.code(), Some(0), "{flag}");
        assert!(output.stderr.is_empty(), "{flag}: stderr stays empty");
        let text = String::from_utf8_lossy(&output.stdout);
        assert!(text.contains("usage:"), "{flag}: {text}");
        assert!(
            text.contains("boardwise.review-geometry/1"),
            "{flag}: {text}"
        );
        assert!(text.contains("16000000"), "{flag}: {text}");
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
    let output = run_text(&["geometry"], &body);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(
        stdout(&output)["clearances"]
            .as_array()
            .expect("clearances is an array")
            .len(),
        4096
    );

    let body = many_queries(4097);
    assert!(body.len() < LIMIT / 4);
    let output = run_text(&["geometry"], &body);
    assert_refusal(&output);
    let message = message_of(&output);
    assert!(message.contains("4097"), "{message}");
    assert!(message.contains("4096"), "{message}");
}

#[test]
fn a_body_over_the_limit_is_refused_rather_than_read() {
    // A *valid* document padded with legal trailing whitespace past the ceiling:
    // if the body were read and parsed it would be answered, so the refusal can
    // only come from the byte cap.
    let mut body = document("", "", "");
    body.push_str(&" ".repeat(LIMIT + 1 - body.len()));
    assert_eq!(body.len(), LIMIT + 1);
    let output = run_with_stdin(&["geometry"], body.as_bytes(), None);
    assert_refusal(&output);
    let message = message_of(&output);
    assert!(message.contains("limit"), "{message}");
    assert!(message.contains(&LIMIT.to_string()), "{message}");

    // One byte under the ceiling is read and answered, so the cap is the boundary
    // and not an off-by-one that refuses legal documents.
    let mut body = document("", "", "");
    body.push_str(&" ".repeat(LIMIT - 1 - body.len()));
    assert_eq!(body.len(), LIMIT - 1);
    let output = run_with_stdin(&["geometry"], body.as_bytes(), None);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(stdout(&output)["clearances"], json!([]));
}
