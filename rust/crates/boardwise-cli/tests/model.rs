//! CLI process contract for `model` (621D2): the canonical-model surface.
//!
//! Every assertion here is about a **real process** — bytes on stdin, bytes on
//! stdout, exit code, and which stream carries what. The unit tests in
//! `boardwise_core::model` own the projection and its refusals; these own the
//! process boundary: success is exit 0 with nothing on stderr, a request the
//! runner cannot carry out is stdout-empty plus one `boardwise.cli-result/1`
//! envelope naming `model`, and a bad *invocation* stays plain usage text.
//!
//! The cwd-independence test is the one that would catch a reintroduced schema or
//! case-book read: it runs the same request from an empty directory and requires
//! the same bytes back.

use serde_json::{Value, json};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

fn command(arguments: &[&str], directory: Option<&Path>) -> Command {
    let mut command = Command::new(env!("CARGO_BIN_EXE_boardwise-cli"));
    command.args(arguments);
    if let Some(directory) = directory {
        command.current_dir(directory);
    }
    command
}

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
    assert_eq!(value["command"], "model");
    assert_eq!(value["exitCode"], 2);
    assert_eq!(value["error"]["code"], "BAD_REQUEST");
    assert!(value.get("payload").is_none());
}

/// A directory cargo keeps for integration-test scratch files.
fn scratch(name: &str) -> PathBuf {
    let path = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("model-cli-{name}"));
    fs::create_dir_all(&path).expect("the scratch directory is creatable");
    path
}

fn board_request() -> String {
    r#"{
      "schema": "boardwise.canonical-model-input/1",
      "domain": "pcb-declarations",
      "documents": [{
        "queryId": "pcb0",
        "identity": {
          "source": "tests/fixtures/public.epro2",
          "boardUuid": "board-uuid-or-empty",
          "title": null,
          "editVersion": "4.1.94"
        },
        "records": [
          {"kind": "layer", "key": 1, "body": {"layerName": "Top Layer", "layerType": "TOP"}},
          {"kind": "stackup", "key": 15,
           "body": {"zIndex": 1002, "material": "内层铜厚", "thickness": 0.598,
                    "permittivity": 0, "lossTangent": null}},
          {"kind": "net", "key": "D+",
           "body": {"differentialName": "DP1", "isPositiveNet": false,
                    "equalLengthGroupName": null}}
        ]
      }]
    }"#
    .to_owned()
}

#[test]
fn one_board_projects_on_stdout_and_exits_zero() {
    let output = run_text(&["model"], &board_request());
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty(), "success writes nothing to stderr");

    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.canonical-model/1");
    assert_eq!(value["domain"], "pcb-declarations");
    let results = value["results"].as_array().expect("results is an array");
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["queryId"], "pcb0");
    assert_eq!(
        results[0]["identity"]["source"],
        "tests/fixtures/public.epro2"
    );
    assert_eq!(results[0]["identity"]["title"], Value::Null);
    assert_eq!(
        results[0]["declarations"]["layers"],
        json!([{"layerId": 1, "name": "Top Layer", "layerType": "TOP"}])
    );
    assert_eq!(
        results[0]["declarations"]["stackup"],
        json!([{"layerId": 15, "zIndex": 1002, "material": "内层铜厚",
                "thickness": 0.598, "permittivity": null, "lossTangent": null}])
    );
    assert_eq!(
        results[0]["declarations"]["netMeta"],
        json!([{"name": "D+", "diffPair": "DP1", "diffPositive": false,
                "equalLengthGroup": null, "netClass": null,
                "declaredDiffWidth": null, "declaredDiffGap": null}])
    );
}

#[test]
fn the_answer_depends_on_stdin_only_not_on_the_current_directory() {
    let body = board_request();
    let from_repository = run_text(&["model"], &body);
    assert_eq!(from_repository.status.code(), Some(0));
    let elsewhere = scratch("only-stdin");
    let from_elsewhere = run_with_stdin(&["model"], body.as_bytes(), Some(&elsewhere));
    assert_eq!(
        from_elsewhere.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&from_elsewhere.stderr)
    );
    assert_eq!(from_elsewhere.stdout, from_repository.stdout);
}

#[test]
fn help_answers_without_reading_the_body_and_exits_zero() {
    for flag in ["-h", "--help"] {
        let output = run_text(&["model", flag], "not json at all");
        assert_eq!(output.status.code(), Some(0));
        assert!(output.stderr.is_empty());
        let text = String::from_utf8_lossy(&output.stdout);
        assert!(text.contains("usage: boardwise-cli model"), "{text}");
        assert!(text.contains("boardwise.canonical-model-input/1"), "{text}");
        assert!(text.contains("262144"), "{text}");
    }
    // Help takes no argument.
    let output = run_text(&["model", "--help", "extra"], "");
    assert_eq!(output.status.code(), Some(2));
    assert!(output.stdout.is_empty());
    let text = String::from_utf8_lossy(&output.stderr);
    assert!(text.contains("usage: boardwise-cli model"), "{text}");
    assert!(text.contains("-h/--help takes no arguments"), "{text}");
}

#[test]
fn a_bad_invocation_is_plain_usage_text_not_the_envelope() {
    let output = run_text(&["model", "pcb0"], "");
    assert_eq!(output.status.code(), Some(2));
    assert!(output.stdout.is_empty());
    let text = String::from_utf8_lossy(&output.stderr);
    assert!(
        text.starts_with("usage: boardwise-cli model < input.json"),
        "plain usage text comes first: {text}"
    );
    assert!(
        text.contains("takes the request on stdin and no arguments"),
        "{text}"
    );
    assert!(
        serde_json::from_slice::<Value>(&output.stderr).is_err(),
        "a usage error is never the JSON envelope"
    );
}

#[test]
fn a_request_the_runner_cannot_carry_out_is_one_envelope_and_exit_two() {
    // A wrong schema tag.
    let wrong_schema = board_request().replace(
        "boardwise.canonical-model-input/1",
        "boardwise.canonical-model-input/2",
    );
    let output = run_text(&["model"], &wrong_schema);
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .unwrap_or_default()
            .contains("schema"),
        "{output:?}"
    );

    // A domain this version does not project.
    let wrong_domain = board_request().replace("pcb-declarations", "kicad-nets");
    let output = run_text(&["model"], &wrong_domain);
    assert_refusal(&output);
    let message = stderr(&output)["error"]["message"]
        .as_str()
        .expect("a message")
        .to_owned();
    assert!(message.contains("kicad-nets"), "{message}");

    // A repeated queryId.
    let duplicate = r#"{
      "schema": "boardwise.canonical-model-input/1",
      "domain": "pcb-declarations",
      "documents": [
        {"queryId": "pcb0", "identity": {"source": "s", "boardUuid": "",
         "title": null, "editVersion": null}, "records": []},
        {"queryId": "pcb0", "identity": {"source": "s", "boardUuid": "",
         "title": null, "editVersion": null}, "records": []}
      ]
    }"#;
    let output = run_text(&["model"], duplicate);
    assert_refusal(&output);

    // Not JSON at all, and an empty body.
    assert_refusal(&run_text(&["model"], "{}"));
    assert_refusal(&run_text(&["model"], ""));
}

#[test]
fn an_empty_request_projects_an_empty_result() {
    let body = r#"{"schema": "boardwise.canonical-model-input/1",
                   "domain": "pcb-declarations", "documents": []}"#;
    let output = run_text(&["model"], body);
    assert_eq!(output.status.code(), Some(0));
    assert!(output.stderr.is_empty());
    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.canonical-model/1");
    assert_eq!(value["results"], json!([]));
}

#[test]
fn the_command_table_states_model() {
    // No command at all: the usage line names every surface, `model` included.
    let output = run_text(&[], "");
    assert_eq!(output.status.code(), Some(2));
    let value = stderr(&output);
    let message = value["error"]["message"].as_str().expect("a message");
    assert!(message.contains("boardwise-cli model"), "{message}");
    assert_eq!(value["command"], "cli");

    // An unknown command names the expected list.
    let output = run_text(&["modelz"], "");
    assert_eq!(output.status.code(), Some(2));
    let value = stderr(&output);
    let message = value["error"]["message"].as_str().expect("a message");
    assert!(message.contains("model"), "{message}");
}

// ------------------------------------------------- 621D3: pcb-connectivity

/// One real connectivity request over the same `model` surface: the root tag is
/// shared with `pcb-declarations`, so the `domain` string is the whole dispatch.
fn connectivity_request() -> String {
    r#"{
      "schema": "boardwise.canonical-model-input/1",
      "domain": "pcb-connectivity",
      "documents": [{
        "queryId": "pcb0",
        "identity": {
          "source": "tests/fixtures/public.epro2",
          "boardUuid": "pcb1",
          "title": null,
          "editVersion": "4.1.94"
        },
        "connectivity": {
          "project": {"title": "public"},
          "placements": [{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
            "attrs": {"Channel ID": "R1"}
          }],
          "pads": [{"componentId": "c1", "pinNumber": "2", "net": "GND"},
                   {"componentId": "c1", "pinNumber": "1", "net": null}],
          "padNets": [{"componentId": "c1", "pinNumber": "1", "net": "+5V"}],
          "devices": {"dev1": {"title": "10k",
                               "attributes": {"Value": "10k", "Symbol": "sym1"}}},
          "footprints": {"fp1": "R0805"},
          "symbols": {"sym1": {"1": "A", "2": "B"}}
        }
      }]
    }"#
    .to_owned()
}

#[test]
fn one_connectivity_document_projects_on_stdout_and_exits_zero() {
    let output = run_text(&["model"], &connectivity_request());
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty(), "success writes nothing to stderr");

    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.canonical-model/1");
    assert_eq!(value["domain"], "pcb-connectivity");
    let results = value["results"].as_array().expect("results is an array");
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["queryId"], "pcb0");
    assert_eq!(results[0]["identity"]["boardUuid"], "pcb1");
    assert_eq!(results[0]["identity"]["title"], Value::Null);
    let design = &results[0]["design"];
    assert_eq!(design["components"][0]["designator"], "R1");
    assert_eq!(design["components"][0]["uid"], "c1");
    assert_eq!(design["components"][0]["value"], "10k");
    assert_eq!(design["components"][0]["footprint"], "R0805");
    assert_eq!(
        design["components"][0]["pins"],
        json!([
            {"number": "1", "name": "A", "net": "+5V"},
            {"number": "2", "name": "B", "net": "GND"},
        ])
    );
    assert_eq!(
        design["nets"],
        json!([
            {"name": "+5V", "pins": [["R1", "1"]]},
            {"name": "GND", "pins": [["R1", "2"]]},
        ])
    );
    assert_eq!(design["raw"], json!({"project": {"title": "public"}}));
    assert_eq!(design["duplicateDesignators"], json!([]));
    assert_eq!(design["pinWires"], Value::Null);
}

#[test]
fn a_connectivity_request_the_runner_cannot_carry_out_is_one_envelope_and_exit_two() {
    // A domain this request cannot use: the declarations projection owns the
    // other tag, and a third value is refused by name.
    let wrong_domain = connectivity_request().replace("pcb-connectivity", "kicad-nets");
    let output = run_text(&["model"], &wrong_domain);
    assert_refusal(&output);
    let message = stderr(&output)["error"]["message"]
        .as_str()
        .expect("a message")
        .to_owned();
    assert!(message.contains("kicad-nets"), "{message}");

    // A connectivity request that states a field this domain does not read.
    let unknown = connectivity_request().replace(
        "\"project\": {\"title\": \"public\"},",
        "\"project\": {\"title\": \"public\"}, \"nets\": [],",
    );
    let output = run_text(&["model"], &unknown);
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .unwrap_or_default()
            .contains("nets"),
        "{output:?}"
    );

    // A repeated queryId, and an empty body.
    let duplicate = r#"{
      "schema": "boardwise.canonical-model-input/1",
      "domain": "pcb-connectivity",
      "documents": [
        {"queryId": "pcb0", "identity": {"source": "s", "boardUuid": "",
         "title": null, "editVersion": null},
         "connectivity": {"project": {}, "placements": [], "pads": [], "padNets": [],
                          "devices": {}, "footprints": {}, "symbols": {}}},
        {"queryId": "pcb0", "identity": {"source": "s", "boardUuid": "",
         "title": null, "editVersion": null},
         "connectivity": {"project": {}, "placements": [], "pads": [], "padNets": [],
                          "devices": {}, "footprints": {}, "symbols": {}}}
      ]
    }"#;
    let output = run_text(&["model"], duplicate);
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .unwrap_or_default()
            .contains("queryId"),
        "{output:?}"
    );
    assert_refusal(&run_text(&["model"], ""));
}

// ------------------------------------------------------ 621D4: pcb-design

/// One real `pcb-design` request: raw library documents plus the context they
/// resolve against, answered as one library **and** one design.
fn design_request() -> String {
    r#"{
      "schema": "boardwise.canonical-model-input/1",
      "domain": "pcb-design",
      "documents": [{
        "queryId": "pcb0",
        "identity": {
          "source": "tests/fixtures/public.epro2",
          "boardUuid": "pcb1",
          "title": null,
          "editVersion": "4.1.94"
        },
        "designInput": {
          "project": {"title": "public"},
          "placements": [{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
            "attrs": {"Channel ID": "R1"}
          }],
          "pads": [{"componentId": "c1", "pinNumber": "2", "net": "GND"},
                   {"componentId": "c1", "pinNumber": "1", "net": null}],
          "padNets": [{"componentId": "c1", "pinNumber": "1", "net": "+5V"}],
          "libraryDocuments": [
            {"docType": "DEVICE", "uuid": "dev1",
             "records": [{"type": "META", "id": "META",
                          "body": {"title": " first ", "attributes": {"Symbol": "sym1"}}},
                         {"type": "META", "id": "META",
                          "body": {"title": "10k", "attributes": {"Value": "10k",
                                                                  "Symbol": "sym1"}}}]},
            {"docType": "FOOTPRINT", "uuid": "fp1",
             "records": [{"type": "META", "id": "META", "body": {"title": "R0805"}}]},
            {"docType": "SYMBOL", "uuid": "sym1",
             "records": [{"type": "PIN", "id": "p1", "body": {"zIndex": 1}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Number", "value": "1", "parentId": "p1"}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Name", "value": "A", "parentId": "p1"}},
                         {"type": "PIN", "id": null, "body": {"zIndex": 2}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Number", "value": "2", "parentId": "e2"}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Name", "value": "B", "parentId": "e2"}}]}
          ]
        }
      }]
    }"#
    .to_owned()
}

#[test]
fn one_design_document_projects_library_and_design_on_stdout_and_exits_zero() {
    let output = run_text(&["model"], &design_request());
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty(), "success writes nothing to stderr");

    let value = stdout(&output);
    assert_eq!(value["schema"], "boardwise.canonical-model/1");
    assert_eq!(value["domain"], "pcb-design");
    let results = value["results"].as_array().expect("results is an array");
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["queryId"], "pcb0");
    assert_eq!(results[0]["identity"]["boardUuid"], "pcb1");
    assert_eq!(results[0]["identity"]["title"], Value::Null);

    // The library half is the PCB reading: last META wins, the title is not
    // trimmed away and the SYMBOL walk filed both pins.
    let library = &results[0]["library"];
    assert_eq!(
        library["devices"],
        json!({"dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}})
    );
    assert_eq!(library["footprints"], json!({"fp1": "R0805"}));
    assert_eq!(library["symbols"], json!({"sym1": {"1": "A", "2": "B"}}));

    // …and the design half was assembled from it in the same process.
    let design = &results[0]["design"];
    assert_eq!(design["components"][0]["designator"], "R1");
    assert_eq!(design["components"][0]["value"], "10k");
    assert_eq!(design["components"][0]["footprint"], "R0805");
    assert_eq!(
        design["components"][0]["pins"],
        json!([
            {"number": "1", "name": "A", "net": "+5V"},
            {"number": "2", "name": "B", "net": "GND"},
        ])
    );
    assert_eq!(
        design["nets"],
        json!([
            {"name": "+5V", "pins": [["R1", "1"]]},
            {"name": "GND", "pins": [["R1", "2"]]},
        ])
    );
    assert_eq!(design["raw"], json!({"project": {"title": "public"}}));
    assert_eq!(design["duplicateDesignators"], json!([]));
    assert_eq!(design["pinWires"], Value::Null);
}

#[test]
fn a_design_request_the_runner_cannot_carry_out_is_one_envelope_and_exit_two() {
    // A library document type this domain does not read.
    let wrong_type =
        design_request().replace("\"docType\": \"SYMBOL\"", "\"docType\": \"SCHEMATIC\"");
    let output = run_text(&["model"], &wrong_type);
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .unwrap_or_default()
            .contains("SCHEMATIC"),
        "{output:?}"
    );

    // A field the design input does not state: the context tables and the raw
    // documents are read together, and nothing else is.
    let unknown = design_request().replace(
        "\"libraryDocuments\": [",
        "\"deviceMetas\": {}, \"libraryDocuments\": [",
    );
    let output = run_text(&["model"], &unknown);
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .unwrap_or_default()
            .contains("deviceMetas"),
        "{output:?}"
    );
}

// ---------------------------------------------- 621D5: pcb-design-stream

/// The 621D4 board again — same documents, same context — stated the other way:
/// each library document carries its **surviving record lines** instead of
/// canonical `{type, id, body}` records. Only real processes are compared here,
/// so the parity assertion below is two processes' stdout.
fn stream_request() -> String {
    r#"{
      "schema": "boardwise.canonical-model-input/1",
      "domain": "pcb-design-stream",
      "documents": [{
        "queryId": "pcb0",
        "identity": {
          "source": "tests/fixtures/public.epro2",
          "boardUuid": "pcb1",
          "title": null,
          "editVersion": "4.1.94"
        },
        "designInput": {
          "project": {"title": "public"},
          "placements": [{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
            "attrs": {"Channel ID": "R1"}
          }],
          "pads": [{"componentId": "c1", "pinNumber": "2", "net": "GND"},
                   {"componentId": "c1", "pinNumber": "1", "net": null}],
          "padNets": [{"componentId": "c1", "pinNumber": "1", "net": "+5V"}],
          "libraryDocuments": [
            {"docType": "DEVICE", "uuid": "dev1",
             "text": "{\"type\":\"META\",\"id\":\"META\"}||{\"title\":\" first \",\"attributes\":{\"Symbol\":\"sym1\"}}|\n{\"type\":\"META\",\"id\":\"META\"}||{\"title\":\"10k\",\"attributes\":{\"Value\":\"10k\",\"Symbol\":\"sym1\"}}|\n{\"type\":\"WIRE\",\"id\":\"w1\"}||{\"length\":3}"},
            {"docType": "FOOTPRINT", "uuid": "fp1",
             "text": "{\"type\":\"META\",\"id\":\"META\"}||{\"title\":\"R0805\"}|"},
            {"docType": "SYMBOL", "uuid": "sym1",
             "text": "{\"type\":\"PIN\",\"id\":\"p1\"}||{\"zIndex\":1}|\n{\"type\":\"ATTR\",\"id\":null}||{\"key\":\"Pin Number\",\"value\":\"1\",\"parentId\":\"p1\"}|\n{\"type\":\"ATTR\",\"id\":null}||{\"key\":\"Pin Name\",\"value\":\"A\",\"parentId\":\"p1\"}|\n{\"type\":\"PIN\",\"id\":null}||{\"zIndex\":2}|\n{\"type\":\"ATTR\",\"id\":null}||{\"key\":\"Pin Number\",\"value\":\"2\",\"parentId\":\"e2\"}|\n{\"type\":\"ATTR\",\"id\":null}||{\"key\":\"Pin Name\",\"value\":\"B\",\"parentId\":\"e2\"}|"}
          ]
        }
      }]
    }"#
    .to_owned()
}

#[test]
fn one_stream_document_answers_the_canonical_processes_library_and_design() {
    let streamed = run_text(&["model"], &stream_request());
    assert_eq!(
        streamed.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&streamed.stderr)
    );
    assert!(
        streamed.stderr.is_empty(),
        "success writes nothing to stderr"
    );

    let value = stdout(&streamed);
    assert_eq!(value["schema"], "boardwise.canonical-model/1");
    assert_eq!(value["domain"], "pcb-design-stream");
    let results = value["results"].as_array().expect("results is an array");
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["queryId"], "pcb0");
    assert_eq!(
        results[0]["identity"],
        serde_json::json!({
            "source": "tests/fixtures/public.epro2",
            "boardUuid": "pcb1",
            "title": null,
            "editVersion": "4.1.94",
        })
    );

    // The last record of the DEVICE fragment is an unterminated bodyful line —
    // the V4 EOF shape — and it is one more record this domain does not read.
    let library = &results[0]["library"];
    assert_eq!(
        library["devices"],
        json!({"dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}})
    );
    assert_eq!(library["footprints"], json!({"fp1": "R0805"}));
    assert_eq!(library["symbols"], json!({"sym1": {"1": "A", "2": "B"}}));
    assert_eq!(results[0]["design"]["components"][0]["value"], "10k");
    assert_eq!(
        results[0]["design"]["nets"],
        json!([
            {"name": "+5V", "pins": [["R1", "1"]]},
            {"name": "GND", "pins": [["R1", "2"]]},
        ])
    );

    // The canonical domain's own process answers the same two halves: the only
    // difference between the two answers is the root domain.
    let canonical = run_text(&["model"], &design_request());
    assert_eq!(canonical.status.code(), Some(0));
    let canonical = stdout(&canonical);
    assert_eq!(canonical["domain"], "pcb-design");
    assert_eq!(results[0]["library"], canonical["results"][0]["library"]);
    assert_eq!(results[0]["design"], canonical["results"][0]["design"]);
}

#[test]
fn a_damaged_fragment_line_is_one_envelope_and_exit_two() {
    // The FOOTPRINT fragment's only line is replaced by text the EPRU framing
    // cannot decode: the refusal names the domain's line and exits 2.
    let broken = stream_request().replace(
        r#"{\"type\":\"META\",\"id\":\"META\"}||{\"title\":\"R0805\"}|"#,
        "not a record line",
    );
    assert_ne!(broken, stream_request(), "the replacement landed");
    let output = run_text(&["model"], &broken);
    let message = stderr(&output);
    assert_refusal(&output);
    let message = message["error"]["message"].as_str().unwrap_or_default();
    assert!(
        message.contains("libraryDocuments[1].text[0]"),
        "the refusal names the line: {message}"
    );
}

// --------------------------------------------------------- 621D6: pcb-board

/// The declaration records 621D2's domain takes, and 621D6 states beside the
/// design input: two layers and two nets, one of each repeated.
fn board_declarations() -> Value {
    json!([
        {"kind": "layer", "key": 1, "body": {"layerName": "TopLayer", "layerType": "SIGNAL"}},
        {"kind": "layer", "key": 2,
         "body": {"layerName": "BottomLayer", "layerType": "SIGNAL"}},
        {"kind": "stackup", "key": 1,
         "body": {"zIndex": 1001, "material": "FR4", "thickness": 1.378,
                  "permittivity": 4.5, "lossTangent": 0.02}},
        {"kind": "net", "key": "GND",
         "body": {"differentialName": null, "isPositiveNet": null}},
        {"kind": "net", "key": "+5V",
         "body": {"differentialName": " D+ ", "isPositiveNet": true}},
    ])
}

/// The 621D4 board: one resistor, its three library documents and the pads that
/// connect it.
fn board_design_input() -> Value {
    json!({
        "project": {"title": "public"},
        "placements": [{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
            "attrs": {"Channel ID": "R1"}
        }],
        "pads": [{"componentId": "c1", "pinNumber": "2", "net": "GND"},
                 {"componentId": "c1", "pinNumber": "1", "net": null}],
        "padNets": [{"componentId": "c1", "pinNumber": "1", "net": "+5V"}],
        "libraryDocuments": [
            {"docType": "DEVICE", "uuid": "dev1",
             "records": [{"type": "META", "id": "META",
                          "body": {"title": " first ", "attributes": {"Symbol": "sym1"}}},
                         {"type": "META", "id": "META",
                          "body": {"title": "10k", "attributes": {"Value": "10k",
                                                                  "Symbol": "sym1"}}}]},
            {"docType": "FOOTPRINT", "uuid": "fp1",
             "records": [{"type": "META", "id": "META", "body": {"title": "R0805"}}]},
            {"docType": "SYMBOL", "uuid": "sym1",
             "records": [{"type": "PIN", "id": "p1", "body": {"zIndex": 1}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Number", "value": "1", "parentId": "p1"}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Name", "value": "A", "parentId": "p1"}},
                         {"type": "PIN", "id": null, "body": {"zIndex": 2}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Number", "value": "2", "parentId": "e2"}},
                         {"type": "ATTR", "id": null,
                          "body": {"key": "Pin Name", "value": "B", "parentId": "e2"}}]}
        ]
    })
}

fn board_identity() -> Value {
    json!({
        "source": "tests/fixtures/public.epro2",
        "boardUuid": "pcb1",
        "title": null,
        "editVersion": "4.1.94",
    })
}

/// One document, stated for whichever of the three domains the caller names: the
/// same records and the same design input reach all three, so their answers are
/// comparable process for process.
fn board_document_request(domain: &str) -> String {
    let mut document = serde_json::Map::new();
    document.insert("queryId".to_owned(), json!("pcb0"));
    document.insert("identity".to_owned(), board_identity());
    match domain {
        // 621D2's own spelling of the declaration records.
        "pcb-declarations" => {
            document.insert("records".to_owned(), board_declarations());
        }
        // 621D4's own spelling of the context tables.
        "pcb-design" => {
            document.insert("designInput".to_owned(), board_design_input());
        }
        // 621D6 states both halves in one document.
        _ => {
            document.insert("declarations".to_owned(), board_declarations());
            document.insert("designInput".to_owned(), board_design_input());
        }
    }
    serde_json::to_string(&json!({
        "schema": "boardwise.canonical-model-input/1",
        "domain": domain,
        "documents": [Value::Object(document)],
    }))
    .expect("the request serialises")
}

/// One real `model` process over that request: exit 0, nothing on stderr.
fn run_board(domain: &str) -> Value {
    let output = run_text(&["model"], &board_document_request(domain));
    assert_eq!(
        output.status.code(),
        Some(0),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty(), "success writes nothing to stderr");
    stdout(&output)
}

#[test]
fn one_board_document_answers_declarations_library_and_design_in_one_process() {
    // One process answers both halves; the two older domains answer them one at a
    // time, and the three answers are compared field for field. The comparison is
    // the claim: this domain adds a document shape, not a reading.
    let board = run_board("pcb-board");
    assert_eq!(board["schema"], "boardwise.canonical-model/1");
    assert_eq!(board["domain"], "pcb-board");
    let results = board["results"].as_array().expect("results is an array");
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["queryId"], "pcb0");
    assert_eq!(results[0]["identity"], board_identity());
    assert_eq!(
        results[0]["declarations"]["layers"],
        json!([
            {"layerId": 1, "name": "TopLayer", "layerType": "SIGNAL"},
            {"layerId": 2, "name": "BottomLayer", "layerType": "SIGNAL"},
        ])
    );
    assert_eq!(
        results[0]["declarations"]["netMeta"][1]["diffPair"], "D+",
        "the net name is stripped, as 621D2 strips it"
    );
    assert_eq!(
        results[0]["library"]["devices"],
        json!({"dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}})
    );
    assert_eq!(results[0]["design"]["components"][0]["value"], "10k");

    // …and the same bytes, split across the two domains 621D5 still had to ask
    // separately, give the same three halves.
    let declarations = run_board("pcb-declarations");
    assert_eq!(declarations["domain"], "pcb-declarations");
    assert_eq!(
        results[0]["declarations"],
        declarations["results"][0]["declarations"]
    );
    let design = run_board("pcb-design");
    assert_eq!(design["domain"], "pcb-design");
    assert_eq!(results[0]["library"], design["results"][0]["library"]);
    assert_eq!(results[0]["design"], design["results"][0]["design"]);
    assert_eq!(
        results[0]["identity"],
        declarations["results"][0]["identity"]
    );
    assert_eq!(results[0]["identity"], design["results"][0]["identity"]);
}

#[test]
fn a_board_request_the_runner_cannot_carry_out_is_one_envelope_and_exit_two() {
    // 621D2's `records` is a different domain's spelling: this document states
    // `declarations`, and an unknown field is refused by name, not ignored.
    let records_here = serde_json::to_string(&json!({
        "schema": "boardwise.canonical-model-input/1",
        "domain": "pcb-board",
        "documents": [{
            "queryId": "pcb0",
            "identity": board_identity(),
            "declarations": board_declarations(),
            "designInput": board_design_input(),
            "records": [],
        }],
    }))
    .expect("the request serialises");
    let output = run_text(&["model"], &records_here);
    assert_refusal(&output);
    assert!(
        stderr(&output)["error"]["message"]
            .as_str()
            .unwrap_or_default()
            .contains("\"records\""),
        "{output:?}"
    );

    // A declaration kind this domain does not read: the refusal names the record.
    let wrong_kind = serde_json::to_string(&json!({
        "schema": "boardwise.canonical-model-input/1",
        "domain": "pcb-board",
        "documents": [{
            "queryId": "pcb0",
            "identity": board_identity(),
            "declarations": [{"kind": "track", "key": 1, "body": {}}],
            "designInput": board_design_input(),
        }],
    }))
    .expect("the request serialises");
    let output = run_text(&["model"], &wrong_kind);
    assert_refusal(&output);
    let message = stderr(&output)["error"]["message"]
        .as_str()
        .unwrap_or_default()
        .to_owned();
    assert!(message.contains("track"), "{message}");
    assert!(
        message.contains("documents[0].declarations[0].kind"),
        "{message}"
    );
}
