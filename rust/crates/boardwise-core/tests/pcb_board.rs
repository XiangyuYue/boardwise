//! 621D6: `pcb-board` — declarations **and** library + design in one answer.
//!
//! Two things are asserted here and they are different claims:
//!
//! * the **combination** — a document states 621D2's declaration records beside
//!   621D4's design input, and one result carries all three halves, in request
//!   order, with each document's own identity;
//! * the **sameness** — the `declarations` half equals what domain
//!   `pcb-declarations` answers for the same records, and the `library`/`design`
//!   halves equal what domain `pcb-design` answers for the same design input. A
//!   batch that answered its own readings would pass the first claim and fail the
//!   second, which is why both are compared against a **real** request to the
//!   other domain instead of against a literal this file wrote.
//!
//! The negative cases are the shared input contract's teeth: a wrong schema tag,
//! a wrong domain, a repeated `queryId`, an unknown field at each level, a
//! mistyped declaration/library row, a declaration kind this domain does not read,
//! and both ceilings (documents and work items, the latter counting declaration
//! records **and** placements/pads/padNets/library records). The schema half
//! validates the two `contracts/json` files with the same
//! `schema::validate_document`/`check_schema` the 540C runner uses — the schemas
//! are a contract file, never a production input.

use boardwise_core::model::project_document as declarations_project_document;
use boardwise_core::model::project_json as model_project_json;
use boardwise_core::pcb_board::{
    PCBBOARD_DOCUMENT_LIMIT, PCBBOARD_DOMAIN, PCBBOARD_INPUT_LIMIT_BYTES, PCBBOARD_INPUT_SCHEMA,
    PCBBOARD_SCHEMA, PCBBOARD_WORK_ITEM_LIMIT, project_document, project_json,
};
use boardwise_core::pcb_design::project_document as design_project_document;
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

fn identity(board_uuid: &str) -> Value {
    json!({
        "source": "tests/fixtures/public.epro2",
        "boardUuid": board_uuid,
        "title": Value::Null,
        "editVersion": "4.1.94",
    })
}

/// A design input with all five fields stated: 「read nothing」 and 「not read」
/// never look the same here.
fn design_input(
    placements: Value,
    pads: Value,
    pad_nets: Value,
    library_documents: Value,
) -> Value {
    json!({
        "project": {"title": "synthetic"},
        "placements": placements,
        "pads": pads,
        "padNets": pad_nets,
        "libraryDocuments": library_documents,
    })
}

fn empty_design_input() -> Value {
    design_input(json!([]), json!([]), json!([]), json!([]))
}

fn document(query_id: &str, identity: Value, declarations: Value, design: Value) -> Value {
    json!({
        "queryId": query_id,
        "identity": identity,
        "declarations": declarations,
        "designInput": design,
    })
}

fn request(documents: Value) -> Value {
    json!({
        "schema": PCBBOARD_INPUT_SCHEMA,
        "domain": PCBBOARD_DOMAIN,
        "documents": documents,
    })
}

fn single(declarations: Value, design: Value) -> Value {
    request(Value::Array(vec![document(
        "pcb0",
        identity("pcb1"),
        declarations,
        design,
    )]))
}

fn library_document(doc_type: &str, uuid: Value, records: Value) -> Value {
    json!({"docType": doc_type, "uuid": uuid, "records": records})
}

fn record(kind: &str, id: Value, body: Value) -> Value {
    json!({"type": kind, "id": id, "body": body})
}

/// One declaration record, in 621D2's shape.
fn declaration(kind: &str, key: Value, body: Value) -> Value {
    json!({"kind": kind, "key": key, "body": body})
}

fn projections(value: &Value) -> Value {
    let projected = project_document(value).unwrap_or_else(|error| panic!("{error}"));
    assert_eq!(projected["schema"], PCBBOARD_SCHEMA);
    assert_eq!(projected["domain"], PCBBOARD_DOMAIN);
    projected
}

fn refusal(value: &Value) -> String {
    format!(
        "{}",
        project_document(value).expect_err("this request is refused")
    )
}

/// The declarations of a real `pcb-declarations` request over the same records.
fn declarations_domain(records: Value) -> Value {
    let request = json!({
        "schema": PCBBOARD_INPUT_SCHEMA,
        "domain": "pcb-declarations",
        "documents": [{"queryId": "pcb0", "identity": identity("pcb1"), "records": records}],
    });
    declarations_project_document(&request).expect("the declarations domain answers")["results"][0]
        ["declarations"]
        .clone()
}

/// The library and the design of a real `pcb-design` request over the same input.
fn design_domain(design: &Value) -> (Value, Value) {
    let request = json!({
        "schema": PCBBOARD_INPUT_SCHEMA,
        "domain": "pcb-design",
        "documents": [{"queryId": "pcb0", "identity": identity("pcb1"), "designInput": design}],
    });
    let projected = design_project_document(&request).expect("the design domain answers");
    (
        projected["results"][0]["library"].clone(),
        projected["results"][0]["design"].clone(),
    )
}

// ------------------------------------------------------------ the combination

/// R1 at `pcb1`: one resistor, its DEVICE/FOOTPRINT/SYMBOL documents, three
/// declaration records for two of its nets, and the pads that connect it.
fn resistor_design_input() -> Value {
    design_input(
        json!([{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
            "attrs": {"Channel ID": "R1"},
        }]),
        json!([
            {"componentId": "c1", "pinNumber": "2", "net": "GND"},
            {"componentId": "c1", "pinNumber": "1", "net": null},
        ]),
        json!([{"componentId": "c1", "pinNumber": "1", "net": "+5V"}]),
        json!([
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
                          "body": {"key": "Pin Name", "value": "B", "parentId": "e2"}}]},
        ]),
    )
}

fn resistor_declarations() -> Value {
    json!([
        {"kind": "layer", "key": 1, "body": {"layerName": "TopLayer", "layerType": "SIGNAL"}},
        {"kind": "layer", "key": 2,
         "body": {"layerName": "BottomLayer", "layerType": "SIGNAL"}},
        {"kind": "stackup", "key": 1,
         "body": {"zIndex": 1001, "material": "FR4", "thickness": 1.378,
                  "permittivity": 4.5, "lossTangent": 0.02}},
        {"kind": "net", "key": "GND",
         "body": {"differentialName": null, "isPositiveNet": null,
                  "equalLengthGroupName": null}},
        {"kind": "net", "key": "+5V",
         "body": {"differentialName": " D+ ", "isPositiveNet": true,
                  "equalLengthGroupName": "L1"}},
    ])
}

#[test]
fn one_document_answers_declarations_library_and_design_together() {
    let projected = projections(&single(resistor_declarations(), resistor_design_input()));
    let results = projected["results"]
        .as_array()
        .expect("results is an array");
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["queryId"], "pcb0");
    assert_eq!(results[0]["identity"]["boardUuid"], "pcb1");
    assert_eq!(results[0]["identity"]["title"], Value::Null);

    // The declaration half: two layers, one stackup row, two nets.
    let declarations = &results[0]["declarations"];
    assert_eq!(
        declarations["layers"],
        json!([
            {"layerId": 1, "name": "TopLayer", "layerType": "SIGNAL"},
            {"layerId": 2, "name": "BottomLayer", "layerType": "SIGNAL"},
        ])
    );
    assert_eq!(
        declarations["stackup"],
        json!([{
            "layerId": 1, "zIndex": 1001, "material": "FR4", "thickness": 1.378,
            "permittivity": 4.5, "lossTangent": 0.02,
        }])
    );
    assert_eq!(
        declarations["netMeta"],
        json!([
            {"name": "GND", "diffPair": Value::Null, "diffPositive": Value::Null,
             "equalLengthGroup": Value::Null, "netClass": Value::Null,
             "declaredDiffWidth": Value::Null, "declaredDiffGap": Value::Null},
            {"name": "+5V", "diffPair": "D+", "diffPositive": true,
             "equalLengthGroup": "L1", "netClass": Value::Null,
             "declaredDiffWidth": Value::Null, "declaredDiffGap": Value::Null},
        ])
    );

    // The library half, read by 621D4's PCB readings: last META wins, the title
    // is not trimmed away, and the SYMBOL walk filed both pins.
    let library = &results[0]["library"];
    assert_eq!(
        library["devices"],
        json!({"dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}})
    );
    assert_eq!(library["footprints"], json!({"fp1": "R0805"}));
    assert_eq!(library["symbols"], json!({"sym1": {"1": "A", "2": "B"}}));

    // …and the design half was assembled from that same library, in the same
    // process.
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
    assert_eq!(design["raw"], json!({"project": {"title": "synthetic"}}));
    assert_eq!(design["duplicateDesignators"], json!([]));
    assert_eq!(design["crossPageDesignators"], json!({}));
    assert_eq!(design["unprovenNets"], json!({}));
    assert_eq!(design["unprovenReasons"], json!({}));
    assert_eq!(design["pinWires"], Value::Null);
}

#[test]
fn an_empty_declarations_array_keeps_the_library_and_the_design() {
    // The public `device_metas`/`footprint_titles`/`symbol_pin_names` path and a
    // build with no PCB take exactly this shape: no declaration record, but the
    // library and the model are still answered.
    let projected = projections(&single(json!([]), resistor_design_input()));
    let declarations = &projected["results"][0]["declarations"];
    assert_eq!(declarations["layers"], json!([]));
    assert_eq!(declarations["stackup"], json!([]));
    assert_eq!(declarations["netMeta"], json!([]));
    assert_eq!(
        projected["results"][0]["library"]["devices"]["dev1"]["title"],
        "10k"
    );
    assert_eq!(
        projected["results"][0]["design"]["components"]
            .as_array()
            .map(Vec::len),
        Some(1)
    );

    // No declarations *and* no design tables is still one document with three
    // stated halves — never a dropped result.
    let projected = projections(&single(json!([]), empty_design_input()));
    assert_eq!(projected["results"][0]["declarations"]["layers"], json!([]));
    assert_eq!(projected["results"][0]["library"]["devices"], json!({}));
    assert_eq!(projected["results"][0]["design"]["components"], json!([]));
    assert_eq!(
        projected["results"][0]["design"]["raw"]["project"],
        json!({"title": "synthetic"})
    );
}

#[test]
fn a_request_with_no_documents_is_an_empty_answer() {
    let projected = projections(&request(json!([])));
    assert_eq!(projected["results"], json!([]));
}

// --------------------------------------------------------------- the sameness

#[test]
fn the_declarations_half_is_621d2s_own_answer() {
    // Repeats, a repeat at one zIndex and a null-valued net: the three readings
    // 621D2 owns. They are asserted through the parity below as well, so a
    // `pcb-board` declaration walk of its own would have to agree with D2 twice.
    let records = json!([
        {"kind": "layer", "key": 1, "body": {"layerName": "First", "layerType": "SIGNAL"}},
        {"kind": "layer", "key": 1, "body": {"layerName": "Last", "layerType": "PLANE"}},
        {"kind": "layer", "key": 3, "body": {"layerName": "Third", "layerType": "SIGNAL"}},
        // Two rows at one zIndex keep file order; the stable sort is what says so.
        {"kind": "stackup", "key": 9, "body": {"zIndex": 2, "material": "B", "thickness": 1}},
        {"kind": "stackup", "key": 8, "body": {"zIndex": 1, "material": "C", "thickness": 2}},
        {"kind": "stackup", "key": 7, "body": {"zIndex": 2, "material": "A", "thickness": 3}},
        {"kind": "net", "key": "N1", "body": {"differentialName": "first"}},
        {"kind": "net", "key": "N1", "body": {"equalLengthGroupName": "last"}},
    ]);
    let projected = projections(&single(records.clone(), empty_design_input()));
    let declarations = &projected["results"][0]["declarations"];

    // A repeated layer keeps its **first** position and takes the **last** value.
    assert_eq!(
        declarations["layers"],
        json!([
            {"layerId": 1, "name": "Last", "layerType": "PLANE"},
            {"layerId": 3, "name": "Third", "layerType": "SIGNAL"},
        ])
    );
    // Stably sorted by zIndex: the two zIndex=2 rows are in file order (B, A).
    let materials: Vec<&str> = declarations["stackup"]
        .as_array()
        .expect("stackup is an array")
        .iter()
        .map(|row| row["material"].as_str().expect("a material"))
        .collect();
    assert_eq!(materials, ["C", "B", "A"]);
    // A repeated net keeps its first position and takes the last value.
    assert_eq!(declarations["netMeta"][0]["name"], "N1");
    assert_eq!(declarations["netMeta"][0]["diffPair"], Value::Null);
    assert_eq!(declarations["netMeta"][0]["equalLengthGroup"], "last");

    // …and the whole table is what domain `pcb-declarations` answers for the same
    // records — one reading, two domains.
    assert_eq!(declarations, &declarations_domain(records));
}

#[test]
fn the_library_and_the_design_are_621d4s_own_answer() {
    let design_input = resistor_design_input();
    let projected = projections(&single(json!([]), design_input.clone()));
    let (library, design) = design_domain(&design_input);
    assert_eq!(&projected["results"][0]["library"], &library);
    assert_eq!(&projected["results"][0]["design"], &design);

    // The declaration half does not change that answer: the same design input
    // beside a full declaration set answers the same library and design.
    let with_declarations = projections(&single(resistor_declarations(), design_input));
    assert_eq!(&with_declarations["results"][0]["library"], &library);
    assert_eq!(&with_declarations["results"][0]["design"], &design);
}

#[test]
fn two_documents_keep_their_own_tables_and_identity_in_request_order() {
    // Two boards, stated in an order no sort would pick, with disjoint libraries
    // and disjoint declarations: a shared table or a re-derived identity would
    // show up as one document's row under the other's queryId.
    let first = document(
        "pcb-second",
        identity("board-second"),
        json!([{"kind": "net", "key": "SECOND_ONLY",
                "body": {"differentialName": null}}]),
        design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([library_document(
                "DEVICE",
                json!("dev-second"),
                json!([record("META", json!("META"), json!({"title": "second"}))]),
            )]),
        ),
    );
    let second = document(
        "pcb-first",
        identity("board-first"),
        json!([{"kind": "net", "key": "FIRST_ONLY",
                "body": {"equalLengthGroupName": "L9"}}]),
        design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([library_document(
                "DEVICE",
                json!("dev-first"),
                json!([record("META", json!("META"), json!({"title": "first"}))]),
            )]),
        ),
    );
    let projected = projections(&request(json!([first, second])));
    let results = projected["results"]
        .as_array()
        .expect("results is an array");
    assert_eq!(results.len(), 2);
    // Request order, not queryId order.
    assert_eq!(results[0]["queryId"], "pcb-second");
    assert_eq!(results[1]["queryId"], "pcb-first");
    assert_eq!(results[0]["identity"]["boardUuid"], "board-second");
    assert_eq!(results[1]["identity"]["boardUuid"], "board-first");
    // Each declaration table and each library belongs to its own document.
    assert_eq!(
        results[0]["declarations"]["netMeta"][0]["name"],
        "SECOND_ONLY"
    );
    assert_eq!(
        results[1]["declarations"]["netMeta"][0]["name"],
        "FIRST_ONLY"
    );
    assert_eq!(
        results[1]["declarations"]["netMeta"][0]["equalLengthGroup"],
        "L9"
    );
    assert_eq!(
        results[0]["library"]["devices"],
        json!({"dev-second": {"title": "second", "attributes": {}}})
    );
    assert_eq!(
        results[1]["library"]["devices"],
        json!({"dev-first": {"title": "first", "attributes": {}}})
    );
}

// ------------------------------------------------------------------ refusals

#[test]
fn a_request_outside_the_root_contract_is_refused_by_name() {
    let mut wrong_schema = single(json!([]), empty_design_input());
    wrong_schema["schema"] = json!("boardwise.canonical-model-input/2");
    let message = refusal(&wrong_schema);
    assert!(
        message.contains("unsupported canonical-model input schema"),
        "{message}"
    );

    // The `pcb-declarations` domain is not this one: the domain string picks the
    // projection, and another domain is answered by its own entry point.
    let mut wrong_domain = single(json!([]), empty_design_input());
    wrong_domain["domain"] = json!("pcb-declarations");
    let message = refusal(&wrong_domain);
    assert!(message.contains("pcb-declarations"), "{message}");
    assert!(message.contains("pcb-board"), "{message}");

    let mut bad_domain = single(json!([]), empty_design_input());
    bad_domain["domain"] = json!(7);
    let message = refusal(&bad_domain);
    assert!(message.contains("domain string"), "{message}");

    let mut root_extra = single(json!([]), empty_design_input());
    root_extra["results"] = json!([]);
    let message = refusal(&root_extra);
    assert!(message.contains("\"results\""), "{message}");
}

#[test]
fn a_repeated_query_id_is_refused() {
    let documents = json!([
        document("pcb0", identity("a"), json!([]), empty_design_input()),
        document("pcb0", identity("b"), json!([]), empty_design_input()),
    ]);
    let message = refusal(&request(documents));
    assert!(message.contains("pcb0"), "{message}");
    assert!(message.contains("queryId"), "{message}");
}

#[test]
fn an_identity_that_is_not_this_shape_is_refused() {
    // A missing host is the empty `boardUuid`, never an absent key.
    let mut missing = single(json!([]), empty_design_input());
    missing["documents"][0]["identity"] = json!({
        "source": "s", "title": null, "editVersion": null,
    });
    let message = refusal(&missing);
    assert!(message.contains("boardUuid"), "{message}");

    // `title` is a string or an explicit null: a number is not 「未知」.
    let mut mistyped = single(json!([]), empty_design_input());
    mistyped["documents"][0]["identity"]["title"] = json!(4.1);
    let message = refusal(&mistyped);
    assert!(message.contains("title"), "{message}");

    // …and the identity object is closed.
    let mut extra = single(json!([]), empty_design_input());
    extra["documents"][0]["identity"]["page"] = json!("1");
    let message = refusal(&extra);
    assert!(message.contains("\"page\""), "{message}");
}

#[test]
fn an_unknown_field_at_each_level_is_refused() {
    // The document states `declarations` beside `designInput`, and nothing else:
    // 621D4's `records` is a different domain's spelling of the same reading.
    let mut document_extra = single(json!([]), empty_design_input());
    document_extra["documents"][0]["deviceMetas"] = json!({});
    let message = refusal(&document_extra);
    assert!(message.contains("\"deviceMetas\""), "{message}");
    let mut records_here = single(json!([]), empty_design_input());
    records_here["documents"][0]["records"] = json!([]);
    let message = refusal(&records_here);
    assert!(message.contains("\"records\""), "{message}");

    // A declaration record states kind/key/body only.
    let mut record_extra = single(
        json!([declaration(
            "layer",
            json!(1),
            json!({"layerName": "TopLayer"}),
        )]),
        empty_design_input(),
    );
    record_extra["documents"][0]["declarations"][0]["order"] = json!(1);
    let message = refusal(&record_extra);
    assert!(message.contains("\"order\""), "{message}");

    // The design input keeps 621D4's five fields and no sixth.
    let mut design_extra = single(json!([]), empty_design_input());
    design_extra["documents"][0]["designInput"]["deviceMetas"] = json!({});
    let message = refusal(&design_extra);
    assert!(message.contains("\"deviceMetas\""), "{message}");

    // …and a library document keeps 621D4's three.
    let library_extra = single(
        json!([]),
        design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([json!({"docType": "DEVICE", "uuid": "dev1", "records": [],
                          "text": ""})]),
        ),
    );
    let message = refusal(&library_extra);
    assert!(message.contains("\"text\""), "{message}");

    // A placement row is closed too.
    let placement_extra = single(
        json!([]),
        design_input(
            json!([{"id": "c1", "designator": "R1", "footprint": null, "deviceId": "",
                    "attrs": {}, "page": "1"}]),
            json!([]),
            json!([]),
            json!([]),
        ),
    );
    let message = refusal(&placement_extra);
    assert!(message.contains("\"page\""), "{message}");
}

#[test]
fn a_mistyped_field_is_refused_by_name() {
    // `declarations` is an array of records, not a table.
    let mut not_an_array = single(json!({}), empty_design_input());
    not_an_array["documents"][0]["declarations"] = json!({"layers": []});
    let message = refusal(&not_an_array);
    assert!(message.contains("declarations"), "{message}");

    // A kind this domain does not read: 621D2's three only.
    let wrong_kind = single(
        json!([declaration("track", json!(1), json!({}))]),
        empty_design_input(),
    );
    let message = refusal(&wrong_kind);
    assert!(message.contains("track"), "{message}");
    assert!(
        message.contains("documents[0].declarations[0].kind"),
        "{message}"
    );

    // A layer key is an integer; a net key is a non-empty string. The wrong
    // spelling for the kind is refused, never coerced.
    let layer_key = single(
        json!([declaration("layer", json!("1"), json!({}))]),
        empty_design_input(),
    );
    let message = refusal(&layer_key);
    assert!(message.contains("integer"), "{message}");
    let net_key = single(
        json!([declaration("net", json!(""), json!({}))]),
        empty_design_input(),
    );
    let message = refusal(&net_key);
    assert!(message.contains("non-empty"), "{message}");

    // A record body is required and is an object.
    let mut null_body = single(
        json!([declaration("layer", json!(1), Value::Null)]),
        empty_design_input(),
    );
    let message = refusal(&null_body);
    assert!(message.contains("body"), "{message}");
    null_body = single(json!([{"kind": "layer", "key": 1}]), empty_design_input());
    let message = refusal(&null_body);
    assert!(message.contains("body"), "{message}");

    // The design input's tables are typed, and the project is an object.
    let mut bad_tables = empty_design_input();
    bad_tables["placements"] = json!({});
    let message = refusal(&single(json!([]), bad_tables));
    assert!(message.contains("placements"), "{message}");
    let mut bad_project = empty_design_input();
    bad_project["project"] = json!("public");
    let message = refusal(&single(json!([]), bad_project));
    assert!(message.contains("project"), "{message}");

    // A library document type this domain does not read, and a mistyped case.
    let bad_doc_type = single(
        json!([]),
        design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([library_document("SCHEMATIC", json!("d1"), json!([]))]),
        ),
    );
    let message = refusal(&bad_doc_type);
    assert!(message.contains("SCHEMATIC"), "{message}");
    let lowercase = single(
        json!([]),
        design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([library_document("device", json!("d1"), json!([]))]),
        ),
    );
    let message = refusal(&lowercase);
    assert!(message.contains("device"), "{message}");

    // A library record's body is an object and its fields are closed: this is
    // 621D4's record contract, reached through the combined document.
    let bad_record = single(
        json!([]),
        design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([library_document(
                "DEVICE",
                json!("dev1"),
                json!([{"type": "META", "id": "META", "body": [], "order": 1}]),
            )]),
        ),
    );
    let message = refusal(&bad_record);
    assert!(
        message.contains("libraryDocuments[0].records[0]"),
        "{message}"
    );
}

// ------------------------------------------------------------------ ceilings

#[test]
fn the_document_ceiling_is_refused_by_name() {
    let documents = |count: usize| {
        let entries: Vec<Value> = (0..count)
            .map(|index| {
                document(
                    &format!("pcb{index}"),
                    identity("pcb1"),
                    json!([]),
                    empty_design_input(),
                )
            })
            .collect();
        request(Value::Array(entries))
    };
    assert_eq!(PCBBOARD_DOCUMENT_LIMIT, 4096);
    let at_limit = projections(&documents(PCBBOARD_DOCUMENT_LIMIT));
    assert_eq!(
        at_limit["results"].as_array().map(Vec::len),
        Some(PCBBOARD_DOCUMENT_LIMIT)
    );
    let message = refusal(&documents(PCBBOARD_DOCUMENT_LIMIT + 1));
    assert!(
        message.contains("4097") && message.contains("4096"),
        "{message}"
    );
}

#[test]
fn the_work_item_ceiling_counts_the_declaration_half_too() {
    // A record neither half reads still costs one work item: the ceiling is a
    // reading budget, not a row count.
    let row = record("WIRE", Value::Null, json!({}));
    let one_declaration = declaration("layer", json!(1), json!({"layerName": "TopLayer"}));
    let library = |count: usize| vec![row.clone(); count];
    let with = |declaration: Value, records: usize| {
        single(
            json!([declaration]),
            design_input(
                json!([]),
                json!([]),
                json!([]),
                json!([library_document(
                    "DEVICE",
                    json!("dev1"),
                    Value::Array(library(records))
                )]),
            ),
        )
    };
    assert_eq!(PCBBOARD_WORK_ITEM_LIMIT, 262_144);

    // One declaration record plus 262143 library records is exactly the ceiling,
    // and it is answered: both halves are counted, neither is charged twice.
    let at_limit = projections(&with(one_declaration.clone(), PCBBOARD_WORK_ITEM_LIMIT - 1));
    assert_eq!(
        at_limit["results"][0]["declarations"]["layers"],
        json!([{
            "layerId": 1, "name": "TopLayer", "layerType": "",
        }])
    );
    assert_eq!(at_limit["results"][0]["library"]["devices"], json!({}));

    // …and one record over, on the declaration side alone, is already over.
    let message = refusal(&with(one_declaration.clone(), PCBBOARD_WORK_ITEM_LIMIT));
    assert!(
        message.contains("262145") && message.contains("262144"),
        "{message}"
    );
    // The same on the design side: a full library budget plus one placement.
    let message = refusal(&single(
        json!([]),
        design_input(
            json!([{"id": "c1", "designator": "R1", "footprint": Value::Null,
                    "deviceId": "", "attrs": {}}]),
            json!([]),
            json!([]),
            json!([library_document(
                "DEVICE",
                json!("dev1"),
                Value::Array(library(PCBBOARD_WORK_ITEM_LIMIT)),
            )]),
        ),
    ));
    assert!(
        message.contains("262145") && message.contains("262144"),
        "{message}"
    );
}

#[test]
fn the_byte_ceiling_is_refused_by_the_production_entry_point() {
    assert_eq!(PCBBOARD_INPUT_LIMIT_BYTES, 64 * 1024 * 1024);
    let oversized = vec![b' '; PCBBOARD_INPUT_LIMIT_BYTES + 1];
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
    let body = serde_json::to_vec(&single(resistor_declarations(), resistor_design_input()))
        .expect("the request serialises");
    let projected = model_project_json(&body).expect("the model surface answers");
    assert_eq!(projected["domain"], PCBBOARD_DOMAIN);
    assert_eq!(
        projected["results"][0]["library"]["footprints"]["fp1"],
        "R0805"
    );
    assert_eq!(
        projected["results"][0]["declarations"]["layers"]
            .as_array()
            .map(Vec::len),
        Some(2)
    );

    // The declarations domain still answers its own tag, and is not this one.
    let declarations = json!({
        "schema": PCBBOARD_INPUT_SCHEMA,
        "domain": "pcb-declarations",
        "documents": [{"queryId": "pcb0", "identity": identity("pcb1"), "records": []}],
    });
    let projected =
        model_project_json(&serde_json::to_vec(&declarations).expect("the request serialises"))
            .expect("the declarations domain still answers");
    assert_eq!(projected["domain"], "pcb-declarations");

    // …and so do the design and stream domains, under their own names.
    let design = json!({
        "schema": PCBBOARD_INPUT_SCHEMA,
        "domain": "pcb-design",
        "documents": [{"queryId": "pcb0", "identity": identity("pcb1"),
                       "designInput": empty_design_input()}],
    });
    let projected =
        model_project_json(&serde_json::to_vec(&design).expect("the request serialises"))
            .expect("the design domain still answers");
    assert_eq!(projected["domain"], "pcb-design");
}

#[test]
fn the_two_contract_files_state_this_shape_and_nothing_more() {
    let input_schema = contract("pcb-board-input-v1.schema.json");
    let output_schema = contract("pcb-board-v1.schema.json");
    check_schema(&input_schema).expect("the input schema is inside the subset");
    check_schema(&output_schema).expect("the output schema is inside the subset");

    let request = single(resistor_declarations(), resistor_design_input());
    validate_document(&request, &input_schema).expect("the request matches its schema");
    let projected = projections(&request);
    validate_document(&projected, &output_schema).expect("the answer matches its schema");

    // Teeth: an extra result field, a filled provenance field, an extra key in a
    // declaration row and a mistyped library row are outside the stated shape.
    let mut extra = projected.clone();
    extra["results"][0]["records"] = json!([]);
    assert!(
        validate_document(&extra, &output_schema).is_err(),
        "a result states five fields, not six"
    );
    let mut filled = projected.clone();
    filled["results"][0]["design"]["unprovenNets"] = json!({"GND": "unproven"});
    assert!(
        validate_document(&filled, &output_schema).is_err(),
        "an empty provenance field is stated, not filled"
    );
    let mut declarations_extra = projected.clone();
    declarations_extra["results"][0]["declarations"]["layers"][0]["copper"] = json!(true);
    assert!(
        validate_document(&declarations_extra, &output_schema).is_err(),
        "a layer row states layerId/name/layerType only"
    );
    let mut mistyped = projected.clone();
    mistyped["results"][0]["library"]["devices"]["dev1"] = json!("10k");
    assert!(
        validate_document(&mistyped, &output_schema).is_err(),
        "a device row is an object, not a bare title"
    );
    let mut wrong_domain = projected;
    wrong_domain["domain"] = json!("pcb-design");
    assert!(validate_document(&wrong_domain, &output_schema).is_err());

    // On the input side, the document's fourth field is the one this domain
    // adds, and the declaration record is 621D2's.
    let mut missing_declarations = request.clone();
    missing_declarations["documents"][0]
        .as_object_mut()
        .expect("a document object")
        .remove("declarations");
    assert!(validate_document(&missing_declarations, &input_schema).is_err());
    let mut extra_record = request;
    extra_record["documents"][0]["declarations"][0]["order"] = json!(1);
    assert!(validate_document(&extra_record, &input_schema).is_err());
}
