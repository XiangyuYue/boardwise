//! Contract tests for the canonical model's fourth domain (621D5): the library
//! and the `DesignModel` read from **surviving EPRU record text**.
//!
//! These pin the two things this domain adds to 621D4 — and the one thing it must
//! not add:
//!
//! * the record rows are framed by the existing `.epru` line reader, so the V3
//!   terminator and the V4 EOF (bodyful, unterminated) shape are legal input,
//!   while a malformed line, an empty body, a non-object body and a non-string
//!   envelope id are refused by name, at the line they came from;
//! * the library and the design come out **identical** to what the same records
//!   answer through `pcb-design`, because both go through the same D4 assembly —
//!   every parity assertion below compares the two answers field for field and
//!   requires only `domain` to differ;
//! * consistency is not adjudicated here: a superseded `META` line, or a
//!   `DOCHEAD` line, does not change the answer, because this side reads the
//!   lines as written and reads no `DOCHEAD` for a version.
//!
//! The negative cases are the input contract's teeth: a wrong schema tag, a
//! wrong domain in both directions, a repeated `queryId`, an unknown field at
//! each level, a mistyped library row, a `records` array where this domain states
//! `text`, and all three ceilings. The schema half validates the two
//! `contracts/json` files with the same `schema::validate_document`/
//! `check_schema` the 540C runner uses — the schemas are a contract file, never a
//! production input.

use boardwise_core::model::project_json as model_project_json;
use boardwise_core::pcb_design::{
    PCBDESIGN_DOCUMENT_LIMIT, PCBDESIGN_DOMAIN, PCBDESIGN_INPUT_LIMIT_BYTES,
    PCBDESIGN_INPUT_SCHEMA, PCBDESIGN_SCHEMA, PCBDESIGN_WORK_ITEM_LIMIT,
    project_document as design_project_document,
};
use boardwise_core::pcb_design_stream::{PCBDESIGNSTREAM_DOMAIN, project_document, project_json};
use boardwise_core::schema::{check_schema, validate_document};
use serde_json::{Value, json};
use std::fs;
use std::path::{Path, PathBuf};

fn repository_root() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR"))
        .ancestors()
        .nth(3)
        .expect("repository root")
        .to_path_buf()
}

fn contract(name: &str) -> Value {
    let path = repository_root().join("contracts/json").join(name);
    let text = fs::read_to_string(&path).unwrap_or_else(|error| {
        panic!("{} is readable: {error}", path.display());
    });
    serde_json::from_str(&text).expect("a contract schema is JSON")
}

fn identity() -> Value {
    json!({
        "source": "tests/fixtures/public.epro2",
        "boardUuid": "pcb1",
        "title": Value::Null,
        "editVersion": "4.1.94",
    })
}

/// One design input. All five fields are stated: 「read nothing」 and 「not read」
/// never look the same.
fn design_input(
    placements: Value,
    pads: Value,
    pad_nets: Value,
    library_documents: Value,
) -> Value {
    json!({
        "project": {"title": "public"},
        "placements": placements,
        "pads": pads,
        "padNets": pad_nets,
        "libraryDocuments": library_documents,
    })
}

fn document(query_id: &str, design_input: Value) -> Value {
    json!({"queryId": query_id, "identity": identity(), "designInput": design_input})
}

fn stream_request(documents: Value) -> Value {
    json!({
        "schema": PCBDESIGN_INPUT_SCHEMA,
        "domain": PCBDESIGNSTREAM_DOMAIN,
        "documents": documents,
    })
}

fn canonical_request(documents: Value) -> Value {
    json!({
        "schema": PCBDESIGN_INPUT_SCHEMA,
        "domain": PCBDESIGN_DOMAIN,
        "documents": documents,
    })
}

/// A stream library document: the surviving record lines, joined the way the
/// Python side slices them out of one raw text block.
fn fragment(doc_type: &str, uuid: Value, lines: &[&str]) -> Value {
    json!({"docType": doc_type, "uuid": uuid, "text": lines.join("\n")})
}

/// The same document as 621D4 states it: canonical `{type, id, body}` records.
fn canonical_document(doc_type: &str, uuid: Value, records: Value) -> Value {
    json!({"docType": doc_type, "uuid": uuid, "records": records})
}

fn single_stream(design_input: Value) -> Value {
    stream_request(Value::Array(vec![document("pcb0", design_input)]))
}

fn single_canonical(design_input: Value) -> Value {
    canonical_request(Value::Array(vec![document("pcb0", design_input)]))
}

fn projections(value: &Value) -> Value {
    let projected = project_document(value).unwrap_or_else(|error| panic!("{error}"));
    assert_eq!(projected["schema"], PCBDESIGN_SCHEMA);
    assert_eq!(projected["domain"], PCBDESIGNSTREAM_DOMAIN);
    projected
}

fn refusal(value: &Value) -> String {
    format!(
        "{}",
        project_document(value).expect_err("this request is refused")
    )
}

/// The two transports must answer the same library and the same design: only
/// the root `domain` is allowed to differ.
fn assert_same_answer(stream_request: &Value, canonical_request: &Value) {
    let streamed = projections(stream_request);
    let canonical = design_project_document(canonical_request)
        .unwrap_or_else(|error| panic!("the canonical twin answers: {error}"));
    assert_eq!(canonical["schema"], PCBDESIGN_SCHEMA);
    assert_eq!(canonical["domain"], PCBDESIGN_DOMAIN);
    let left = streamed["results"].as_array().expect("results is an array");
    let right = canonical["results"]
        .as_array()
        .expect("results is an array");
    assert_eq!(left.len(), right.len(), "one result per requested document");
    for (streamed, canonical) in left.iter().zip(right) {
        assert_eq!(streamed["queryId"], canonical["queryId"]);
        assert_eq!(streamed["identity"], canonical["identity"]);
        assert_eq!(
            streamed["library"], canonical["library"],
            "the stream must not read a library 621D4 would not read"
        );
        assert_eq!(
            streamed["design"], canonical["design"],
            "the design is the same assembly, not a second one"
        );
    }
}

/// The synthetic board both transports read: a DEVICE with a superseded META, a
/// FOOTPRINT, a SYMBOL whose two pins are filed under an id and an `e<zIndex>`
/// key, and a context whose pads and padNets disagree on pin 1.
fn board_lines() -> Vec<&'static str> {
    vec![
        r#"{"type":"META","id":"META"}||{"title":" first ","attributes":{"Symbol":"sym1"}}|"#,
        r#"{"type":"META","id":"META"}||{"title":"10k","attributes":{"Value":"10k","Symbol":"sym1"}}|"#,
    ]
}

fn footprint_lines() -> Vec<&'static str> {
    vec![r#"{"type":"META","id":"META"}||{"title":"R0805"}|"#]
}

fn symbol_lines() -> Vec<&'static str> {
    vec![
        r#"{"type":"PIN","id":"p1"}||{"zIndex":1}|"#,
        r#"{"type":"ATTR","id":"a1"}||{"key":"Pin Number","value":"1","parentId":"p1"}|"#,
        r#"{"type":"ATTR","id":"a2"}||{"key":"Pin Name","value":"A","parentId":"p1"}|"#,
        r#"{"type":"PIN","id":null}||{"zIndex":2}|"#,
        r#"{"type":"ATTR","id":"a3"}||{"key":"Pin Number","value":"2","parentId":"e2"}|"#,
        r#"{"type":"ATTR","id":"a4"}||{"key":"Pin Name","value":"B","parentId":"e2"}|"#,
    ]
}

fn board_placements() -> Value {
    json!([{
        "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
        "attrs": {"Channel ID": "R1"},
    }])
}

fn board_pads() -> Value {
    json!([{"componentId": "c1", "pinNumber": "2", "net": "GND"},
           {"componentId": "c1", "pinNumber": "1", "net": null}])
}

fn board_pad_nets() -> Value {
    json!([{"componentId": "c1", "pinNumber": "1", "net": "+5V"}])
}

fn stream_board() -> Value {
    single_stream(design_input(
        board_placements(),
        board_pads(),
        board_pad_nets(),
        json!([
            fragment("DEVICE", json!("dev1"), &board_lines()),
            fragment("FOOTPRINT", json!("fp1"), &footprint_lines()),
            fragment("SYMBOL", json!("sym1"), &symbol_lines()),
        ]),
    ))
}

fn canonical_board() -> Value {
    single_canonical(design_input(
        board_placements(),
        board_pads(),
        board_pad_nets(),
        json!([
            canonical_document(
                "DEVICE",
                json!("dev1"),
                json!([
                    {"type": "META", "id": "META",
                     "body": {"title": " first ", "attributes": {"Symbol": "sym1"}}},
                    {"type": "META", "id": "META",
                     "body": {"title": "10k", "attributes": {"Value": "10k",
                                                             "Symbol": "sym1"}}},
                ]),
            ),
            canonical_document(
                "FOOTPRINT",
                json!("fp1"),
                json!([{"type": "META", "id": "META", "body": {"title": "R0805"}}]),
            ),
            canonical_document(
                "SYMBOL",
                json!("sym1"),
                json!([
                    {"type": "PIN", "id": "p1", "body": {"zIndex": 1}},
                    {"type": "ATTR", "id": "a1",
                     "body": {"key": "Pin Number", "value": "1", "parentId": "p1"}},
                    {"type": "ATTR", "id": "a2",
                     "body": {"key": "Pin Name", "value": "A", "parentId": "p1"}},
                    {"type": "PIN", "id": null, "body": {"zIndex": 2}},
                    {"type": "ATTR", "id": "a3",
                     "body": {"key": "Pin Number", "value": "2", "parentId": "e2"}},
                    {"type": "ATTR", "id": "a4",
                     "body": {"key": "Pin Name", "value": "B", "parentId": "e2"}},
                ]),
            ),
        ]),
    ))
}

// ------------------------------------------------------------ the same answer

#[test]
fn surviving_record_text_answers_the_d4_library_and_design_field_for_field() {
    let streamed = projections(&stream_board());
    let result = &streamed["results"][0];

    // The library half is the PCB reading, not 038L/M/N's differential one.
    assert_eq!(
        result["library"]["devices"],
        json!({"dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}})
    );
    assert_eq!(result["library"]["footprints"], json!({"fp1": "R0805"}));
    assert_eq!(
        result["library"]["symbols"],
        json!({"sym1": {"1": "A", "2": "B"}})
    );

    // …and the design half was assembled from it in the same pass.
    assert_eq!(result["design"]["components"][0]["designator"], "R1");
    assert_eq!(result["design"]["components"][0]["value"], "10k");
    assert_eq!(result["design"]["components"][0]["footprint"], "R0805");
    assert_eq!(
        result["design"]["components"][0]["pins"],
        json!([{"number": "1", "name": "A", "net": "+5V"},
               {"number": "2", "name": "B", "net": "GND"}])
    );
    assert_eq!(
        result["design"]["raw"],
        json!({"project": {"title": "public"}})
    );
    assert_eq!(result["identity"], identity());

    // The answer is 621D4's answer: the parity assertion is the whole point of
    // the batch, so it is made against the canonical twin, not against a literal.
    assert_same_answer(&stream_board(), &canonical_board());
}

#[test]
fn a_superseded_meta_line_only_obeys_last_wins_and_is_never_adjudicated() {
    // This is an ordering fact, not a consistency proof: the `1k` line wins
    // nothing because last-META-wins reads the later `10k` line either way. The
    // mirror image is why this domain must not promise anything about smuggling —
    // an extra *later* META wins the same reading a real one would, and telling
    // the two apart is the consistent view's job (and the differential's), not
    // this side's.
    let smuggled = single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([fragment("DEVICE", json!("dev1"), &board_lines())]),
    ));
    let surviving = single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([fragment("DEVICE", json!("dev1"), &board_lines()[1..])]),
    ));
    let smuggled_answer = projections(&smuggled);
    assert_eq!(
        smuggled_answer["results"][0]["library"],
        projections(&surviving)["results"][0]["library"]
    );
    assert_eq!(
        smuggled_answer["results"][0]["library"]["devices"]["dev1"]["title"],
        "10k"
    );

    // A later line wins, exactly as the reading says: nothing here is
    // "superseded" in this side's eyes.
    let appended = single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([fragment(
            "DEVICE",
            json!("dev1"),
            &[
                board_lines()[1],
                r#"{"type":"META","id":"META"}||{"title":"22k"}|"#,
            ],
        )]),
    ));
    assert_eq!(
        projections(&appended)["results"][0]["library"]["devices"]["dev1"]["title"],
        "22k"
    );
}

#[test]
fn a_dochead_line_is_refused_because_a_fragment_states_surviving_records_only() {
    // The fragment is one library document's surviving records and never its own
    // head: a `DOCHEAD` line is a slice that took a document boundary along, so
    // it is refused at the line rather than read as one more record or used to
    // choose a version.
    let with_dochead = fragment(
        "DEVICE",
        json!("dev1"),
        &[
            r#"{"type":"DOCHEAD","id":"h1"}||{"docType":"DEVICE","ticket":"other"}|"#,
            board_lines()[0],
            board_lines()[1],
        ],
    );
    let message = refusal(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([with_dochead]),
    )));
    assert!(
        message.contains("documents[0].designInput.libraryDocuments[0].text[0]"),
        "{message}"
    );
    assert!(message.contains("DOCHEAD"), "{message}");
    assert!(
        !message.contains("10k"),
        "no record of the fragment is read once a head is refused: {message}"
    );
}

#[test]
fn the_two_pin_keys_and_the_open_run_are_the_d4_walk() {
    // A `parentId` that names a written field does not fall back to the open run,
    // an `e<zIndex>` key addresses its own slot, and a missing `parentId` lands on
    // the open run — all of it 621D4's two-phase walk, unchanged by the transport.
    let lines = [
        r#"{"type":"PIN","id":"p1"}||{"zIndex":1}|"#,
        r#"{"type":"ATTR","id":"a1"}||{"key":"Pin Number","value":"1","parentId":"p1"}|"#,
        r#"{"type":"ATTR","id":"a2"}||{"key":"Pin Name","value":"A","parentId":"p1"}|"#,
        r#"{"type":"PIN","id":null}||{"zIndex":2}|"#,
        r#"{"type":"ATTR","id":"a3"}||{"key":"Pin Number","value":"2"}|"#,
        r#"{"type":"ATTR","id":"a4"}||{"key":"Pin Name","value":"B"}|"#,
        r#"{"type":"ATTR","id":"a5"}||{"key":"Pin Name","value":"HIDDEN","parentId":"p1"}|"#,
        r#"{"type":"ATTR","id":"a6"}||{"key":"Pin Type","value":"passive","parentId":"p1"}|"#,
    ];
    let streamed = projections(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([fragment("SYMBOL", json!("sym1"), &lines)]),
    )));
    assert_eq!(
        streamed["results"][0]["library"]["symbols"],
        json!({"sym1": {"1": "A", "2": "B"}})
    );

    let canonical = single_canonical(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([canonical_document(
            "SYMBOL",
            json!("sym1"),
            json!([
                {"type": "PIN", "id": "p1", "body": {"zIndex": 1}},
                {"type": "ATTR", "id": "a1",
                 "body": {"key": "Pin Number", "value": "1", "parentId": "p1"}},
                {"type": "ATTR", "id": "a2",
                 "body": {"key": "Pin Name", "value": "A", "parentId": "p1"}},
                {"type": "PIN", "id": null, "body": {"zIndex": 2}},
                {"type": "ATTR", "id": "a3", "body": {"key": "Pin Number", "value": "2"}},
                {"type": "ATTR", "id": "a4", "body": {"key": "Pin Name", "value": "B"}},
                {"type": "ATTR", "id": "a5",
                 "body": {"key": "Pin Name", "value": "HIDDEN", "parentId": "p1"}},
                {"type": "ATTR", "id": "a6",
                 "body": {"key": "Pin Type", "value": "passive", "parentId": "p1"}},
            ]),
        )]),
    ));
    assert_same_answer(
        &single_stream(design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([fragment("SYMBOL", json!("sym1"), &lines)]),
        )),
        &canonical,
    );
}

#[test]
fn a_device_row_is_last_meta_and_last_document_wins_across_fragments() {
    let streamed = projections(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([
            fragment("DEVICE", json!("dev1"), &board_lines()[0..1]),
            fragment("DEVICE", json!("dev1"), &board_lines()[1..]),
        ]),
    )));
    assert_eq!(
        streamed["results"][0]["library"]["devices"]["dev1"]["title"],
        "10k"
    );
}

#[test]
fn an_empty_fragment_keeps_its_document_and_contributes_no_library_row() {
    let streamed = projections(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([
            fragment("DEVICE", json!("dev1"), &[]),
            fragment("SYMBOL", json!("sym1"), &[]),
        ]),
    )));
    let result = &streamed["results"][0];
    assert_eq!(
        result["library"],
        json!({"devices": {}, "footprints": {}, "symbols": {}})
    );
    assert_eq!(result["design"]["components"], json!([]));
    assert_eq!(result["design"]["nets"], json!([]));
    assert_eq!(
        result["design"]["raw"],
        json!({"project": {"title": "public"}})
    );
    // An empty batch is a legal empty answer, with no process and no document.
    let empty = projections(&stream_request(json!([])));
    assert_eq!(empty["results"], json!([]));
}

// ----------------------------------------------------------- the two line shapes

#[test]
fn a_v3_terminated_line_and_a_v4_unterminated_last_line_are_both_legal() {
    let terminated = projections(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([fragment("DEVICE", json!("dev1"), &board_lines()[1..])]),
    )));
    // The V4 EOF shape: the final record states its body without the terminator.
    let unterminated = projections(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([fragment(
            "DEVICE",
            json!("dev1"),
            &[
                r#"{"type":"META","id":"META"}||{"title":"10k","attributes":{"Value":"10k","Symbol":"sym1"}}"#
            ],
        )]),
    )));
    assert_eq!(
        terminated["results"][0]["library"],
        unterminated["results"][0]["library"]
    );
}

#[test]
fn an_empty_body_line_is_refused_by_name_and_never_repaired() {
    // `{env}||` is the V4 EOF shape of an empty-body record and `{env}|||` is the
    // terminated one: the consistent view a fragment is sliced from excludes both,
    // so this side refuses them at the line instead of inventing `{}` or dropping
    // a record it was told survived.
    for text in [
        r#"{"type":"META","id":"META"}||"#,
        r#"{"type":"META","id":"META"}|||"#,
        r#"{"type":"META","id":"META"}||   |"#,
    ] {
        let message = refusal(&single_stream(design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([{"docType": "DEVICE", "uuid": "dev1", "text": text}]),
        )));
        assert!(message.contains("empty body"), "{text}: {message}");
        assert!(
            message.contains("documents[0].designInput.libraryDocuments[0].text[0]"),
            "{text}: {message}"
        );
    }
}

#[test]
fn a_body_that_is_not_an_object_is_refused_by_name() {
    for body in ["[1,2]", "\"text\"", "7", "true", "null"] {
        let text = format!("{{\"type\":\"META\",\"id\":\"META\"}}||{body}|");
        let message = refusal(&single_stream(design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([{"docType": "DEVICE", "uuid": "dev1", "text": text}]),
        )));
        assert!(
            message.contains("body that is not a JSON object"),
            "{body}: {message}"
        );
    }
}

#[test]
fn a_line_that_is_not_a_record_line_and_a_non_string_id_are_refused_by_line() {
    let framed = format!("{}\nnot a record line", board_lines()[1]);
    let message = refusal(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([{"docType": "DEVICE", "uuid": "dev1", "text": framed}]),
    )));
    assert!(
        message.contains("documents[0].designInput.libraryDocuments[0].text[1]"),
        "the refusal names the second line: {message}"
    );
    assert!(message.contains("EPRU"), "{message}");

    // A blank-looking line is not a record either: it has no envelope at all.
    let blank = format!("{}\n   ", board_lines()[1]);
    let message = refusal(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([{"docType": "DEVICE", "uuid": "dev1", "text": blank}]),
    )));
    assert!(message.contains("text[1]"), "{message}");

    // 621D4's record id is `string|null`; a bool or a number is damage.
    for id in ["42", "true", "{\"a\":1}"] {
        let text = format!("{{\"type\":\"META\",\"id\":{id}}}||{{\"title\":\"x\"}}|");
        let message = refusal(&single_stream(design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([{"docType": "DEVICE", "uuid": "dev1", "text": text}]),
        )));
        assert!(message.contains("envelope id"), "{id}: {message}");
    }

    // An absent id is the null 621D4 states, so it is not damage.
    let anon = r#"{"type":"META"}||{"title":"x"}|"#;
    let projected = projections(&single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([{"docType": "DEVICE", "uuid": "dev1", "text": anon}]),
    )));
    assert_eq!(
        projected["results"][0]["library"]["devices"]["dev1"]["title"],
        "x"
    );
}

// ------------------------------------------------------------------- refusals

#[test]
fn a_request_the_runner_cannot_carry_out_is_refused_by_name() {
    let good = || design_input(json!([]), json!([]), json!([]), json!([]));

    // The root tag, the domain — both directions — and the root's field list.
    let mut wrong_schema = single_stream(good());
    wrong_schema["schema"] = json!("boardwise.canonical-model/1");
    assert!(refusal(&wrong_schema).contains("schema"));

    let mut canonical_domain = single_stream(good());
    canonical_domain["domain"] = json!(PCBDESIGN_DOMAIN);
    assert!(refusal(&canonical_domain).contains("pcb-design"));

    let mut missing_domain = single_stream(good());
    missing_domain
        .as_object_mut()
        .expect("an object")
        .remove("domain");
    assert!(refusal(&missing_domain).contains("domain"));

    let mut extra_root = single_stream(good());
    extra_root["records"] = json!([]);
    assert!(refusal(&extra_root).contains("records"));

    // `queryId` and `identity` are 621D2–D4's, read through the same helper.
    let mut empty_query = single_stream(good());
    empty_query["documents"][0]["queryId"] = json!("");
    assert!(refusal(&empty_query).contains("queryId"));

    let twice = stream_request(json!([document("pcb0", good()), document("pcb0", good()),]));
    assert!(refusal(&twice).contains("repeats"));

    let mut missing_identity = single_stream(good());
    missing_identity["documents"][0]["identity"] = json!({"source": "s", "boardUuid": ""});
    assert!(refusal(&missing_identity).contains("title"));

    let mut numeric_identity = single_stream(good());
    numeric_identity["documents"][0]["identity"]["source"] = json!(7);
    assert!(refusal(&numeric_identity).contains("source"));
    let mut extra_identity = single_stream(good());
    extra_identity["documents"][0]["identity"]["client"] = json!("c");
    assert!(refusal(&extra_identity).contains("client"));

    // The design input's four tables and the project are stated, never implied.
    let mut no_pad_nets = single_stream(good());
    no_pad_nets["documents"][0]["designInput"]
        .as_object_mut()
        .expect("an object")
        .remove("padNets");
    assert!(refusal(&no_pad_nets).contains("padNets"));

    let mut project_not_object = single_stream(good());
    project_not_object["documents"][0]["designInput"]["project"] = json!(["public"]);
    assert!(refusal(&project_not_object).contains("project"));

    let mut extra_design_field = single_stream(good());
    extra_design_field["documents"][0]["designInput"]["records"] = json!([]);
    assert!(refusal(&extra_design_field).contains("records"));

    // The library rows: the type set, the uuid type, and `text` instead of
    // `records` — a 621D4 row is not answerable here.
    let row = |value: Value| single_stream(design_input(json!([]), json!([]), json!([]), value));
    assert!(
        refusal(&row(
            json!([{"docType": "SCHEMATIC", "uuid": null, "text": ""}])
        ))
        .contains("SCHEMATIC")
    );
    assert!(refusal(&row(json!([{"docType": "DEVICE", "uuid": 7, "text": ""}]))).contains("uuid"));
    assert!(
        refusal(&row(
            json!([{"docType": "DEVICE", "uuid": "dev1", "records": []}])
        ))
        .contains("records")
    );
    assert!(
        refusal(&row(
            json!([{"docType": "DEVICE", "uuid": "dev1", "text": []}])
        ))
        .contains("text")
    );
    assert!(
        refusal(&row(json!(["not a document"]))).contains("libraryDocuments[0]"),
        "a mistyped library row is refused at its own index"
    );
}

#[test]
fn the_document_ceiling_is_refused_by_name() {
    let request = |count: usize| {
        stream_request(Value::Array(
            (0..count)
                .map(|index| {
                    document(
                        &format!("pcb{index}"),
                        design_input(json!([]), json!([]), json!([]), json!([])),
                    )
                })
                .collect(),
        ))
    };
    assert_eq!(PCBDESIGN_DOCUMENT_LIMIT, 4096);
    let at_limit = projections(&request(PCBDESIGN_DOCUMENT_LIMIT));
    assert_eq!(
        at_limit["results"].as_array().map(Vec::len),
        Some(PCBDESIGN_DOCUMENT_LIMIT)
    );
    let message = refusal(&request(PCBDESIGN_DOCUMENT_LIMIT + 1));
    assert!(
        message.contains("4097") && message.contains("4096"),
        "{message}"
    );
}

#[test]
fn the_work_item_ceiling_counts_fragment_lines_and_is_refused_before_any_reading() {
    // A record line this domain does not read still costs one work item, exactly
    // like a META does: the ceiling is a reading budget, not a row count.
    let line = r#"{"type":"WIRE","id":"w"}||{}|"#;
    let fragment_text = |count: usize| vec![line; count].join("\n");
    let request = |count: usize| {
        single_stream(design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([{"docType": "DEVICE", "uuid": "dev1", "text": fragment_text(count)}]),
        ))
    };
    assert_eq!(PCBDESIGN_WORK_ITEM_LIMIT, 262_144);
    let at_limit = projections(&request(PCBDESIGN_WORK_ITEM_LIMIT));
    assert_eq!(at_limit["results"][0]["library"]["devices"], json!({}));
    let message = refusal(&request(PCBDESIGN_WORK_ITEM_LIMIT + 1));
    assert!(
        message.contains("262145") && message.contains("262144"),
        "{message}"
    );
    // The over-limit fragment is refused before a line is decoded: a line that
    // would itself be refused as damage never gets read.
    let damaged = format!("{line}\nnot a record line");
    let damaged_request = single_stream(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([{"docType": "DEVICE", "uuid": "dev1",
                "text": format!("{}\n{damaged}", fragment_text(PCBDESIGN_WORK_ITEM_LIMIT - 1))}]),
    ));
    assert!(
        refusal(&damaged_request).contains("262145"),
        "the ceiling wins"
    );

    // Placements, pads and padNets are added to the same total.
    let placement = json!({"id": "c1", "designator": "R1", "footprint": Value::Null,
                           "deviceId": "", "attrs": {}});
    let pad = json!({"componentId": "c1", "pinNumber": "1", "net": "GND"});
    for (placements, pads, pad_nets) in [
        (json!([placement]), json!([]), json!([])),
        (json!([]), json!([pad]), json!([])),
        (json!([]), json!([]), json!([pad])),
    ] {
        let message = refusal(&single_stream(design_input(
            placements,
            pads,
            pad_nets,
            json!([{"docType": "DEVICE", "uuid": "dev1",
                    "text": fragment_text(PCBDESIGN_WORK_ITEM_LIMIT)}]),
        )));
        assert!(
            message.contains("262145") && message.contains("262144"),
            "{message}"
        );
    }
}

#[test]
fn the_byte_ceiling_is_refused_by_the_production_entry_point() {
    assert_eq!(PCBDESIGN_INPUT_LIMIT_BYTES, 64 * 1024 * 1024);
    let oversized = vec![b' '; PCBDESIGN_INPUT_LIMIT_BYTES + 1];
    let message = format!(
        "{}",
        project_json(&oversized).expect_err("a body over the ceiling is refused")
    );
    assert!(
        message.contains("67108865") && message.contains("67108864"),
        "{message}"
    );
}

// -------------------------------------------------- dispatch and the schemas

#[test]
fn the_model_surface_dispatches_this_domain_and_leaves_the_others_alone() {
    let body = serde_json::to_vec(&stream_board()).expect("the request serialises");
    let projected = model_project_json(&body).expect("the model surface answers");
    assert_eq!(projected["domain"], PCBDESIGNSTREAM_DOMAIN);
    assert_eq!(
        projected["results"][0]["library"]["symbols"],
        json!({"sym1": {"1": "A", "2": "B"}})
    );

    // The canonical domain still states its own tag and answers its own records.
    let canonical =
        model_project_json(&serde_json::to_vec(&canonical_board()).expect("serialises"))
            .expect("the canonical domain still answers");
    assert_eq!(canonical["domain"], PCBDESIGN_DOMAIN);

    // A stream request is not answerable by the canonical domain either.
    let mut crossed = canonical_board();
    crossed["documents"][0]["designInput"]["libraryDocuments"] = json!([
        {"docType": "DEVICE", "uuid": "dev1", "text": board_lines().join("\n")}
    ]);
    let message = format!(
        "{}",
        model_project_json(&serde_json::to_vec(&crossed).expect("serialises"))
            .expect_err("a text row is not a canonical record row")
    );
    assert!(message.contains("records"), "{message}");

    // The declarations domain is untouched.
    let declarations = json!({
        "schema": PCBDESIGN_INPUT_SCHEMA,
        "domain": "pcb-declarations",
        "documents": [{"queryId": "pcb0", "identity": identity(), "records": []}],
    });
    let projected = model_project_json(&serde_json::to_vec(&declarations).expect("serialises"))
        .expect("the declarations domain still answers");
    assert_eq!(projected["domain"], "pcb-declarations");
}

#[test]
fn the_two_contract_files_state_this_shape_and_nothing_more() {
    let input_schema = contract("pcb-design-stream-input-v1.schema.json");
    let output_schema = contract("pcb-design-stream-v1.schema.json");
    check_schema(&input_schema).expect("the input schema is inside the subset");
    check_schema(&output_schema).expect("the output schema is inside the subset");

    let request = stream_board();
    validate_document(&request, &input_schema).expect("the request matches its schema");
    let projected = projections(&request);
    validate_document(&projected, &output_schema).expect("the answer matches its schema");

    // Teeth: this domain's answer is tagged for itself, `text` is a string, and a
    // 621D4 row is not a row of this domain.
    let mut canonical_domain = projected.clone();
    canonical_domain["domain"] = json!(PCBDESIGN_DOMAIN);
    assert!(
        validate_document(&canonical_domain, &output_schema).is_err(),
        "the two answers are told apart by their domain"
    );
    let mut wrong_schema = request.clone();
    wrong_schema["schema"] = json!("boardwise.canonical-model/1");
    assert!(validate_document(&wrong_schema, &input_schema).is_err());
    let mut records_row = request.clone();
    records_row["documents"][0]["designInput"]["libraryDocuments"] = json!([
        {"docType": "DEVICE", "uuid": "dev1",
         "records": [{"type": "META", "id": "META", "body": {}}]}
    ]);
    assert!(
        validate_document(&records_row, &input_schema).is_err(),
        "a canonical record row is not this domain's row"
    );
    let mut array_text = request.clone();
    array_text["documents"][0]["designInput"]["libraryDocuments"] = json!([
        {"docType": "DEVICE", "uuid": "dev1", "text": [board_lines()[1]]}
    ]);
    assert!(validate_document(&array_text, &input_schema).is_err());

    // The output file and the canonical one state the same results, bar the tag:
    // a shared `$defs/identity` and the same `library` shape.
    let canonical_schema = contract("pcb-design-v1.schema.json");
    assert_eq!(
        output_schema["properties"]["results"]["items"]["properties"]["library"],
        canonical_schema["properties"]["results"]["items"]["properties"]["library"]
    );
    assert_eq!(
        output_schema["properties"]["results"]["items"]["properties"]["design"],
        canonical_schema["properties"]["results"]["items"]["properties"]["design"]
    );
}
