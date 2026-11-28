//! CLI process contract for `rule` (621D7): the review-rule surface.
//!
//! Every assertion is about a **real process** — bytes in on stdin, bytes out on
//! stdout, exit code, and which stream carries what. The unit tests in
//! `boardwise_core::rule` own the judgement; these own the process boundary: the
//! document is the only input (no case book, no schema file, no current
//! directory), success is exit 0 with nothing on stderr and the
//! `boardwise.review-rule/1` projection on stdout, and a refusal is stdout-empty
//! plus one `boardwise.cli-result/1` envelope naming the command, while a bad
//! *invocation* stays plain usage text.
//!
//! The cwd-independence test is the one that would catch a reintroduced schema
//! read, and the byte-ceiling test is the one that would catch a body read whole
//! and truncated instead of refused.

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
    assert_eq!(value["command"], "rule");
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

fn disc(radius: f64, layer: i64, component: &str, x: f64, y: f64) -> String {
    format!(
        r#"{{"radius":{radius},"layers":[{layer}],"component":"{component}","isPour":false,
             "rings":[[[{x},{y}]]]}}"#
    )
}

fn clearances(id: &str, a: &[usize], b: &[usize]) -> String {
    let a = format!("{a:?}");
    let b = format!("{b:?}");
    [
        ("sl", true, false),
        ("sli", true, true),
        ("pv", false, false),
        ("pvi", false, true),
    ]
    .iter()
    .map(|(suffix, same_layer_only, ignore)| {
        format!(
            r#"{{"queryId":"{id}{suffix}","a":{a},"b":{b},
                 "sameLayerOnly":{same_layer_only},
                 "ignoreWithinComponent":{ignore}}}"#
        )
    })
    .collect::<Vec<_>>()
    .join(",")
}

fn net(name: &str, volts: f64, is_ground: bool) -> String {
    format!(r#"{{"net":"{name}","volts":{volts},"isGround":{is_ground}}}"#)
}

fn pair_with(id: &str, net_a: &str, net_b: &str, clearances_id: &str) -> String {
    format!(
        r#"{{"queryId":"{id}","netA":"{net_a}","netB":"{net_b}",
             "sameLayer":"{clearances_id}sl","sameLayerIgnore":"{clearances_id}sli",
             "planView":"{clearances_id}pv","planViewIgnore":"{clearances_id}pvi"}}"#
    )
}

fn pair(id: &str, net_a: &str, net_b: &str) -> String {
    pair_with(id, net_a, net_b, id)
}

fn document(shapes: &[String], clearances: &[String], nets: &[String], pairs: &[String]) -> String {
    format!(
        r#"{{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing",
             "shapes":[{}],"clearances":[{}],"nets":[{}],"pairs":[{}]}}"#,
        shapes.join(","),
        clearances.join(","),
        nets.join(","),
        pairs.join(",")
    )
}

/// A directory cargo keeps for integration-test scratch files.
fn scratch(name: &str) -> PathBuf {
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("rule-cli-{name}"));
    fs::create_dir_all(&path).expect("the scratch directory is creatable");
    path
}

/// The smallest pair the contract takes, repeated `count` times: a count test
/// must not double as a byte-limit test.
fn many_pairs(count: usize) -> String {
    let pairs: Vec<String> = (0..count)
        .map(|index| pair_with(&format!("p{index}"), "GND", "PGND", "c0"))
        .collect();
    document(
        &[],
        &[clearances("c0", &[], &[])],
        &[net("GND", 0.0, true), net("PGND", 0.0, true)],
        &pairs,
    )
}

#[test]
fn every_exit_projects_on_stdout_and_exits_zero() {
    // Four pairs over five shapes: an exemption, a pass, a shortfall and a
    // cross-layer drop, one row each, in request order.
    let shapes = [
        disc(1.0, 1, "", 0.0, 0.0),
        disc(1.0, 1, "", 3.0, 0.0),
        disc(1.0, 1, "", 100.0, 0.0),
        disc(1.0, 1, "", 110.0, 0.0),
        disc(1.0, 1, "", 200.0, 0.0),
        disc(1.0, 1, "", 205.0, 0.0),
        disc(1.0, 2, "", 300.0, 0.0),
    ];
    let body = document(
        &shapes,
        &[
            clearances("grounds", &[0], &[1]),
            clearances("far", &[2], &[3]),
            clearances("tight", &[4], &[5]),
            clearances("faces", &[4], &[6]),
        ],
        &[
            net("GND", 0.0, true),
            net("PGND", 0.0, true),
            net("+24V", 24.0, false),
            net("N24", 0.0, false),
            net("+5V", 5.0, false),
            net("N5", 0.0, false),
        ],
        &[
            pair("grounds", "GND", "PGND"),
            pair("far", "+24V", "N24"),
            pair("tight", "+5V", "N5"),
            pair("faces", "+5V", "N5"),
        ],
    );
    let output = run_text(&["rule"], &body);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty(), "success writes nothing to stderr");
    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.review-rule/1");
    assert_eq!(value["name"], "pcb-voltage-spacing");
    let rows = value["pairs"].as_array().expect("pairs is an array");
    let summary: Vec<(&str, Value)> = rows
        .iter()
        .map(|row| {
            (
                row["queryId"].as_str().expect("queryId"),
                row["verdict"].clone(),
            )
        })
        .collect();
    assert_eq!(
        summary,
        vec![
            ("grounds", json!("exempt_one_node")),
            ("far", json!("pass")),
            ("tight", json!("shortfall")),
            ("faces", json!("unmeasurable")),
        ]
    );
    // The reported row carries its severity and its band; the others do not.
    assert_eq!(rows[2]["severity"], "WARN");
    assert_eq!(rows[2]["requiredMil"], 4.0);
    assert_eq!(rows[0]["severity"], Value::Null);
    assert_eq!(
        rows[3]["measured"],
        json!({"a": null, "b": null, "distance": null})
    );
}

#[test]
fn the_answer_depends_on_stdin_only_not_on_the_current_directory() {
    let body = many_pairs(2);
    let from_repository = run_text(&["rule"], &body);
    assert_eq!(from_repository.status.code(), Some(0));
    // An empty directory: no `contracts/`, no schema file, nothing to read.
    let elsewhere = scratch("only-stdin");
    let from_elsewhere = run_with_stdin(&["rule"], body.as_bytes(), Some(&elsewhere));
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
        r#"{"schema":"boardwise.review-rule/1""#.to_owned(),
    ] {
        assert_refusal(&run_text(&["rule"], &body));
    }
    // An unsupported schema tag: the gate is stated by this surface, by name.
    let output = run_text(
        &["rule"],
        &many_pairs(1).replace("review-rule/1", "review-rule/2"),
    );
    assert_refusal(&output);
    assert!(message_of(&output).contains("unsupported review-rule schema"));
    // An unknown rule name: this surface answers one rule and does not default.
    let output = run_text(
        &["rule"],
        &many_pairs(1).replace("pcb-voltage-spacing", "pcb-track-ampacity"),
    );
    assert_refusal(&output);
    assert!(message_of(&output).contains("unknown rule name"));
}

#[test]
fn records_are_refused_by_name() {
    let nets = [net("GND", 0.0, true), net("PGND", 0.0, true)];
    let cases = [
        (
            // A pair naming a net nobody priced.
            document(
                &[disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 3.0, 0.0)],
                &[clearances("p0", &[0], &[1])],
                &nets,
                &[pair("p0", "GND", "VMOTOR")],
            ),
            "which `nets` does not price",
        ),
        (
            // A shape index past the list.
            document(
                &[disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 3.0, 0.0)],
                &[clearances("p0", &[0], &[9])],
                &nets,
                &[pair("p0", "GND", "PGND")],
            ),
            "shape index 9",
        ),
        (
            // A non-finite number in a shape.
            document(
                &[disc(1.0, 1, "", 0.0, 0.0).replace("\"radius\":1", "\"radius\":1e999")],
                &[clearances("p0", &[0], &[0])],
                &nets,
                &[pair("p0", "GND", "PGND")],
            ),
            "finite",
        ),
        (
            // A record field this domain does not know.
            document(
                &[disc(1.0, 1, "", 0.0, 0.0)
                    .replace("\"isPour\":false", "\"isPour\":false,\"z\":1")],
                &[clearances("p0", &[0], &[0])],
                &nets,
                &[pair("p0", "GND", "PGND")],
            ),
            "extra \"z\"",
        ),
    ];
    for (body, needle) in cases {
        let output = run_text(&["rule"], &body);
        assert_refusal(&output);
        let message = message_of(&output);
        assert!(
            message.contains(needle),
            "{message} did not name {needle:?}"
        );
    }
}

#[test]
fn arguments_are_usage_errors_and_help_is_plain_text() {
    for arguments in [
        vec!["rule", "extra"],
        vec!["rule", "--bogus"],
        vec!["rule", "-h", "extra"],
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
        let output = run_text(&["rule", flag], "");
        assert_eq!(output.status.code(), Some(0), "{flag}");
        assert!(output.stderr.is_empty(), "{flag}: stderr stays empty");
        let text = String::from_utf8_lossy(&output.stdout);
        assert!(text.contains("usage:"), "{flag}: {text}");
        assert!(text.contains("boardwise.review-rule/1"), "{flag}: {text}");
        assert!(text.contains("pcb-voltage-spacing"), "{flag}: {text}");
        assert!(text.contains("67108864"), "{flag}: {text}");
        assert!(text.contains("16000000"), "{flag}: {text}");
        assert!(
            !text.trim_start().starts_with('{'),
            "help is text, not the structured envelope"
        );
    }
}

#[test]
fn the_pair_cap_answers_4096_and_refuses_4097_over_stdin() {
    let body = many_pairs(4096);
    assert!(
        body.len() < LIMIT / 4,
        "the byte ceiling must not be what refuses this body: {} bytes",
        body.len()
    );
    let output = run_text(&["rule"], &body);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(
        stdout(&output)["pairs"]
            .as_array()
            .expect("pairs is an array")
            .len(),
        4096
    );

    let body = many_pairs(4097);
    assert!(body.len() < LIMIT / 4);
    let output = run_text(&["rule"], &body);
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
    let mut body = many_pairs(0);
    body.push_str(&" ".repeat(LIMIT + 1 - body.len()));
    assert_eq!(body.len(), LIMIT + 1);
    let output = run_with_stdin(&["rule"], body.as_bytes(), None);
    assert_refusal(&output);
    let message = message_of(&output);
    assert!(message.contains("limit"), "{message}");
    assert!(message.contains(&LIMIT.to_string()), "{message}");

    // One byte under the ceiling is read and answered, so the cap is the boundary
    // and not an off-by-one that refuses legal documents.
    let mut body = many_pairs(0);
    body.push_str(&" ".repeat(LIMIT - 1 - body.len()));
    assert_eq!(body.len(), LIMIT - 1);
    let output = run_with_stdin(&["rule"], body.as_bytes(), None);
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert_eq!(stdout(&output)["pairs"], json!([]));
}
