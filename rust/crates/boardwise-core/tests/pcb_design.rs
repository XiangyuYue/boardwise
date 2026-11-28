//! Contract tests for the canonical model's third domain (621D4): the raw PCB
//! library projection and the `DesignModel` assembled from it in one batch.
//!
//! These pin the **PCB** library readings, which are deliberately not 038L/M/N's
//! first-wins differential projection: a DEVICE/FOOTPRINT row is last-META and
//! last-document wins, a title is `str(value or "")` and never trimmed, a SYMBOL
//! document whose uuid is falsy is skipped whole, pin fields are filed through
//! the two-phase `id` / `e<zIndex>` slot walk with first-writer-wins semantics,
//! and a `parentId` that hits a slot never falls back to the open run. The design
//! half is the same eight-field `DesignModel` `pcb-connectivity` states, and it
//! must be assembled from the library the same answer carries — a second copy of
//! the tables is the divergence this batch exists to remove.
//!
//! The negative cases are the input contract's teeth: a wrong schema tag, a wrong
//! domain, a repeated `queryId`, an unknown field at each level, a mistyped
//! library row, a container where a library name is expected, and both ceilings.
//! The schema half validates the two `contracts/json` files with the same
//! `schema::validate_document`/`check_schema` the 540C runner uses — the schemas
//! are a contract file, never a production input.

use boardwise_core::model::project_json as model_project_json;
use boardwise_core::pcb_design::{
    PCBDESIGN_DOCUMENT_LIMIT, PCBDESIGN_DOMAIN, PCBDESIGN_INPUT_LIMIT_BYTES,
    PCBDESIGN_INPUT_SCHEMA, PCBDESIGN_SCHEMA, PCBDESIGN_WORK_ITEM_LIMIT, project_document,
    project_json,
};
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

fn document(query_id: &str, design_input: Value) -> Value {
    json!({"queryId": query_id, "identity": identity(), "designInput": design_input})
}

fn request(documents: Value) -> Value {
    json!({
        "schema": PCBDESIGN_INPUT_SCHEMA,
        "domain": PCBDESIGN_DOMAIN,
        "documents": documents,
    })
}

fn single(design_input: Value) -> Value {
    request(Value::Array(vec![document("pcb0", design_input)]))
}

fn library_document(doc_type: &str, uuid: Value, records: Value) -> Value {
    json!({"docType": doc_type, "uuid": uuid, "records": records})
}

fn record(kind: &str, id: Value, body: Value) -> Value {
    json!({"type": kind, "id": id, "body": body})
}

fn projections(value: &Value) -> Value {
    let projected = project_document(value).unwrap_or_else(|error| panic!("{error}"));
    assert_eq!(projected["schema"], PCBDESIGN_SCHEMA);
    assert_eq!(projected["domain"], PCBDESIGN_DOMAIN);
    projected
}

fn library_of(value: &Value) -> Value {
    projections(value)["results"][0]["library"].clone()
}

fn design_of(value: &Value) -> Value {
    projections(value)["results"][0]["design"].clone()
}

fn refusal(value: &Value) -> String {
    format!(
        "{}",
        project_document(value).expect_err("this request is refused")
    )
}

/// One document's library, from raw library documents alone: the public library
/// API's answer, with no PCB table involved.
fn library_from(documents: Value) -> Value {
    library_of(&single(design_input(
        json!([]),
        json!([]),
        json!([]),
        documents,
    )))
}

// ------------------------------------------------------------- DEVICE rows

#[test]
fn a_device_row_is_last_meta_and_last_document_wins() {
    let library = library_from(json!([
        // Two METAs in one document: the **last** one states the row, and it
        // states no attributes, so the first META's are gone with it.
        library_document(
            "DEVICE",
            json!("dev1"),
            json!([
                record(
                    "META",
                    json!("META"),
                    json!({"title": " first ", "attributes": {"Value": "1k"}})
                ),
                record("META", json!("META"), json!({"title": "  second  "})),
            ]),
        ),
        // A second document for the same uuid: last document wins outright.
        library_document(
            "DEVICE",
            json!("dev4"),
            json!([record(
                "META",
                json!("META"),
                json!({"title": "old", "attributes": {"Value": "1k"}})
            )]),
        ),
        library_document(
            "DEVICE",
            json!("dev4"),
            json!([record(
                "META",
                json!("META"),
                json!({"title": "null", "attributes": {"Value": "2k"}})
            )]),
        ),
        // An empty title still occupies its uuid, and absent attributes are `{}`.
        library_document(
            "DEVICE",
            json!("dev2"),
            json!([record("META", json!("META"), json!({"title": ""}))]),
        ),
        // A DEVICE document with no META states nothing; the empty string is a
        // legal uuid key (only `null` is skipped).
        library_document(
            "DEVICE",
            json!("dev3"),
            json!([record("PIN", Value::Null, json!({}))]),
        ),
        library_document(
            "DEVICE",
            json!(""),
            json!([record("META", json!("META"), json!({"title": "no uuid"}))]),
        ),
        library_document(
            "DEVICE",
            Value::Null,
            json!([record("META", json!("META"), json!({"title": "skipped"}))]),
        ),
    ]));
    assert_eq!(
        library["devices"],
        json!({
            "dev1": {"title": "  second  ", "attributes": {}},
            "dev4": {"title": "null", "attributes": {"Value": "2k"}},
            "dev2": {"title": "", "attributes": {}},
            "": {"title": "no uuid", "attributes": {}},
        })
    );
}

#[test]
fn a_device_attributes_block_that_is_not_an_object_is_refused() {
    for attributes in [json!([]), json!(7), json!("Value")] {
        let message = refusal(&single(design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([library_document(
                "DEVICE",
                json!("dev1"),
                json!([record(
                    "META",
                    json!("META"),
                    json!({"title": "t", "attributes": attributes})
                )]),
            )]),
        )));
        assert!(
            message.contains("attributes") && message.contains("optional_object"),
            "{message}"
        );
    }
    // An explicit `null` is `{}`, exactly like `optional_object(None)`.
    let library = library_from(json!([library_document(
        "DEVICE",
        json!("dev1"),
        json!([record(
            "META",
            json!("META"),
            json!({"title": "t", "attributes": Value::Null})
        )]),
    )]));
    assert_eq!(library["devices"]["dev1"]["attributes"], json!({}));
}

// ---------------------------------------------------------- FOOTPRINT rows

#[test]
fn a_footprint_row_is_last_meta_and_last_document_wins_and_an_empty_title_does_not_block() {
    let library = library_from(json!([
        library_document(
            "FOOTPRINT",
            json!("fp1"),
            json!([record("META", json!("META"), json!({"title": "R0805"}))]),
        ),
        // Empty first, named second: the later META wins.
        library_document(
            "FOOTPRINT",
            json!("fp2"),
            json!([
                record("META", json!("META"), json!({"title": ""})),
                record("META", json!("META"), json!({"title": "late"})),
            ]),
        ),
        // Named first, empty second: the last META still wins and the empty
        // title is kept — it is not a 「no title」 marker.
        library_document(
            "FOOTPRINT",
            json!("fp3"),
            json!([
                record("META", json!("META"), json!({"title": "early"})),
                record("META", json!("META"), json!({"title": ""})),
            ]),
        ),
        library_document(
            "FOOTPRINT",
            json!("fp1"),
            json!([record("META", json!("META"), json!({"title": "QFN-32"}))]),
        ),
        library_document(
            "FOOTPRINT",
            Value::Null,
            json!([record("META", json!("META"), json!({"title": "skipped"}))]),
        ),
    ]));
    assert_eq!(
        library["footprints"],
        json!({"fp1": "QFN-32", "fp2": "late", "fp3": ""})
    );
}

// ------------------------------------------------------------- SYMBOL rows

#[test]
fn a_symbol_document_whose_uuid_is_falsy_is_skipped_whole() {
    let named_pin = json!([
        record("PIN", json!("p1"), json!({"zIndex": 1})),
        record(
            "ATTR",
            Value::Null,
            json!({"key": "Pin Number", "value": "1", "parentId": "p1"})
        ),
        record(
            "ATTR",
            Value::Null,
            json!({"key": "Pin Name", "value": "A", "parentId": "p1"})
        ),
    ]);
    let library = library_from(json!([
        library_document("SYMBOL", Value::Null, named_pin.clone()),
        library_document("SYMBOL", json!(""), named_pin),
    ]));
    // DEVICE/FOOTPRINT reject only `null`; SYMBOL rejects the empty string too,
    // because Python's guard is `if not uuid`.
    assert_eq!(library["symbols"], json!({}));
}

#[test]
fn the_two_phase_walk_files_a_pin_under_both_its_id_and_its_e_ref() {
    let library = library_from(json!([library_document(
        "SYMBOL",
        json!("sym1"),
        json!([
            // Filed by the record's own id.
            record("PIN", json!("p1"), json!({"zIndex": 3})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "1", "parentId": "p1"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "A", "parentId": "p1"})
            ),
            // The same pin is also reachable through its synthesised ref, and a
            // PIN with no id of its own is only reachable that way.
            record("PIN", Value::Null, json!({"zIndex": 4})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "2", "parentId": "e4"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "B", "parentId": "e4"})
            ),
            // An ATTR that names nothing falls back to the run the last PIN
            // opened (the missing-id pin at e4).
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "B2"})
            ),
        ]),
    )]));
    // B2 loses to the earlier first-writer value on the open slot.
    assert_eq!(library["symbols"]["sym1"], json!({"1": "A", "2": "B"}));
}

#[test]
fn a_parent_id_that_hits_a_written_field_does_not_fall_back_to_the_open_run() {
    let library = library_from(json!([library_document(
        "SYMBOL",
        json!("sym1"),
        json!([
            record("PIN", json!("p1"), json!({"zIndex": 3})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "1", "parentId": "p1"})
            ),
            // The open run moves to a second pin…
            record("PIN", json!("p2"), json!({"zIndex": 4})),
            // …and this ATTR names the first pin again. Its number is already
            // written, so nothing moves: falling back to the open run would
            // write "2" onto p2.
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "2", "parentId": "p1"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "B", "parentId": "e4"})
            ),
            // A third pin that is named properly, so a regression cannot hide
            // behind an empty table.
            record("PIN", json!("p3"), json!({"zIndex": 5})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "3", "parentId": "p3"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "C", "parentId": "p3"})
            ),
        ]),
    )]));
    assert_eq!(library["symbols"]["sym1"], json!({"3": "C"}));
}

#[test]
fn a_pin_field_is_first_writer_wins_and_a_repeated_number_keeps_the_last_name() {
    let library = library_from(json!([library_document(
        "SYMBOL",
        json!("sym1"),
        json!([
            record("PIN", json!("p1"), json!({"zIndex": 1})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "1", "parentId": "p1"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "A", "parentId": "p1"})
            ),
            // A duplicate attribute on the same pin cannot displace the first.
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "A2", "parentId": "p1"})
            ),
            // A second, distinct pin that also calls itself "1": the table's
            // last name for that number wins.
            record("PIN", json!("p2"), json!({"zIndex": 2})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "1", "parentId": "p2"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "B", "parentId": "p2"})
            ),
        ]),
    )]));
    assert_eq!(library["symbols"]["sym1"], json!({"1": "B"}));
}

#[test]
fn an_empty_table_never_clears_a_uuid_and_a_later_one_replaces_it() {
    let library = library_from(json!([
        library_document(
            "SYMBOL",
            json!("sym1"),
            json!([
                record("PIN", json!("p1"), json!({"zIndex": 1})),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Number", "value": "1", "parentId": "p1"})
                ),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Name", "value": "A", "parentId": "p1"})
                ),
            ]),
        ),
        // `Pin Type` is not read, so this document's table is empty — and an
        // empty table does not overwrite the earlier one.
        library_document(
            "SYMBOL",
            json!("sym1"),
            json!([
                record("PIN", json!("p9"), json!({"zIndex": 9})),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Type", "value": "power", "parentId": "p9"})
                ),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Number", "value": "9", "parentId": "p9"})
                ),
            ]),
        ),
    ]));
    assert_eq!(library["symbols"]["sym1"], json!({"1": "A"}));

    // A SYMBOL document with no PIN at all is skipped by the `not indexed`
    // guard, and a document with no records is skipped the same way.
    let library = library_from(json!([
        library_document(
            "SYMBOL",
            json!("sym2"),
            json!([record("META", json!("META"), json!({"title": "no pins"}))]),
        ),
        library_document("SYMBOL", json!("sym3"), json!([])),
    ]));
    assert_eq!(library["symbols"], json!({}));

    // A later non-empty table for the same uuid replaces it outright.
    let library = library_from(json!([
        library_document(
            "SYMBOL",
            json!("sym1"),
            json!([
                record("PIN", json!("p1"), json!({"zIndex": 1})),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Number", "value": "1", "parentId": "p1"})
                ),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Name", "value": "A", "parentId": "p1"})
                ),
            ]),
        ),
        library_document(
            "SYMBOL",
            json!("sym1"),
            json!([
                record("PIN", json!("p7"), json!({"zIndex": 7})),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Number", "value": "7", "parentId": "p7"})
                ),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Name", "value": "G", "parentId": "p7"})
                ),
            ]),
        ),
    ]));
    assert_eq!(library["symbols"]["sym1"], json!({"7": "G"}));
}

#[test]
fn a_pin_name_is_stripped_and_the_null_literal_is_skipped() {
    let library = library_from(json!([library_document(
        "SYMBOL",
        json!("sym1"),
        json!([
            record("PIN", json!("p1"), json!({"zIndex": 1})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": " 1 ", "parentId": "p1"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "  A  ", "parentId": "p1"})
            ),
            // The lowercase `null` literal is 「nothing declared」, so this pin
            // has a number but no name and never reaches the table.
            record("PIN", json!("p2"), json!({"zIndex": 2})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "2", "parentId": "p2"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": "null", "parentId": "p2"})
            ),
            // `"NULL"` is not the literal the Python walk skips: it is a name.
            record("PIN", json!("p3"), json!({"zIndex": 3})),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Number", "value": "3", "parentId": "p3"})
            ),
            record(
                "ATTR",
                Value::Null,
                json!({"key": "Pin Name", "value": " NULL ", "parentId": "p3"})
            ),
        ]),
    )]));
    assert_eq!(library["symbols"]["sym1"], json!({"1": "A", "3": "NULL"}));
}

#[test]
fn a_container_where_a_library_name_belongs_is_refused_by_name() {
    // A title with a Python `repr()` this slice does not reproduce.
    let title = refusal(&single(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([library_document(
            "DEVICE",
            json!("dev1"),
            json!([record("META", json!("META"), json!({"title": ["a"]}))]),
        )]),
    )));
    assert!(title.contains("repr") && title.contains("title"), "{title}");

    // The same rule for the `e<zIndex>` key a PIN is filed under.
    let z_index = refusal(&single(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([library_document(
            "SYMBOL",
            json!("sym1"),
            json!([record("PIN", json!("p1"), json!({"zIndex": [1]}))]),
        )]),
    )));
    assert!(
        z_index.contains("repr") && z_index.contains("zIndex"),
        "{z_index}"
    );

    // …and for an ATTR value.
    let value = refusal(&single(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([library_document(
            "SYMBOL",
            json!("sym1"),
            json!([
                record("PIN", json!("p1"), json!({"zIndex": 1})),
                record(
                    "ATTR",
                    Value::Null,
                    json!({"key": "Pin Name", "value": {"a": 1}, "parentId": "p1"})
                ),
            ]),
        )]),
    )));
    assert!(value.contains("repr") && value.contains("value"), "{value}");
}

#[test]
fn a_scalar_library_value_keeps_pythons_str_spelling() {
    let library = library_from(json!([library_document(
        "DEVICE",
        json!("dev1"),
        json!([record("META", json!("META"), json!({"title": 4})),]),
    )]));
    assert_eq!(library["devices"]["dev1"]["title"], "4");
    let library = library_from(json!([library_document(
        "DEVICE",
        json!("dev1"),
        json!([record("META", json!("META"), json!({"title": 4.0})),]),
    )]));
    assert_eq!(library["devices"]["dev1"]["title"], "4.0");
    let library = library_from(json!([library_document(
        "DEVICE",
        json!("dev1"),
        json!([record("META", json!("META"), json!({"title": true})),]),
    )]));
    assert_eq!(library["devices"]["dev1"]["title"], "True");
    // A falsy title is the empty string, whatever its type.
    let library = library_from(json!([library_document(
        "DEVICE",
        json!("dev1"),
        json!([
            record("META", json!("META"), json!({"title": 0})),
            record("META", json!("META"), json!({"title": []})),
        ]),
    )]));
    assert_eq!(library["devices"]["dev1"]["title"], "");
}

// ---------------------------------------------------- library and design join

#[test]
fn the_design_is_assembled_from_the_library_the_same_answer_carries() {
    let projected = projections(&single(design_input(
        json!([{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1",
            "attrs": {"Channel ID": "R1"},
        }]),
        json!([
            {"componentId": "c1", "pinNumber": "2", "net": "GND"},
            {"componentId": "c1", "pinNumber": "1", "net": Value::Null},
        ]),
        json!([{"componentId": "c1", "pinNumber": "1", "net": "+5V"}]),
        json!([
            library_document(
                "DEVICE",
                json!("dev1"),
                json!([record(
                    "META",
                    json!("META"),
                    json!({"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}})
                )]),
            ),
            library_document(
                "FOOTPRINT",
                json!("fp1"),
                json!([record("META", json!("META"), json!({"title": "R0805"}))]),
            ),
            library_document(
                "SYMBOL",
                json!("sym1"),
                json!([
                    record("PIN", json!("p1"), json!({"zIndex": 1})),
                    record(
                        "ATTR",
                        Value::Null,
                        json!({"key": "Pin Number", "value": "1", "parentId": "p1"})
                    ),
                    record(
                        "ATTR",
                        Value::Null,
                        json!({"key": "Pin Name", "value": "A", "parentId": "p1"})
                    ),
                    record("PIN", json!("p2"), json!({"zIndex": 2})),
                    record(
                        "ATTR",
                        Value::Null,
                        json!({"key": "Pin Number", "value": "2", "parentId": "p2"})
                    ),
                    record(
                        "ATTR",
                        Value::Null,
                        json!({"key": "Pin Name", "value": "B", "parentId": "p2"})
                    ),
                ]),
            ),
        ]),
    )));
    let result = &projected["results"][0];
    // Identity is echoed field for field, never re-derived.
    assert_eq!(result["identity"], identity());
    assert_eq!(
        result["library"],
        json!({
            "devices": {"dev1": {
                "title": "10k",
                "attributes": {"Value": "10k", "Symbol": "sym1"},
            }},
            "footprints": {"fp1": "R0805"},
            "symbols": {"sym1": {"1": "A", "2": "B"}},
        })
    );
    let design = &result["design"];
    assert_eq!(
        design["components"][0]["pins"],
        json!([
            {"number": "1", "name": "A", "net": "+5V"},
            {"number": "2", "name": "B", "net": "GND"},
        ])
    );
    assert_eq!(design["components"][0]["value"], "10k");
    assert_eq!(design["components"][0]["footprint"], "R0805");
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
    assert_eq!(design["components"][0]["role"], Value::Null);
    assert_eq!(design["components"][0]["block"], Value::Null);
}

#[test]
fn a_device_that_never_reached_the_library_leaves_the_component_nameless() {
    // The `Symbol` pointer resolves only through this document's own library:
    // a uuid the library does not carry cannot borrow a name from elsewhere.
    let design = design_of(&single(design_input(
        json!([{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1", "attrs": {},
        }]),
        json!([{"componentId": "c1", "pinNumber": "1", "net": "GND"}]),
        json!([]),
        json!([library_document(
            "DEVICE",
            json!("dev1"),
            json!([record(
                "META",
                json!("META"),
                json!({"title": "10k", "attributes": {"Symbol": "sym-missing"}})
            )]),
        )]),
    )));
    assert_eq!(design["components"][0]["value"], "10k");
    assert_eq!(design["components"][0]["footprint"], "");
    assert_eq!(
        design["components"][0]["pins"],
        json!([{"number": "1", "name": "", "net": "GND"}])
    );
}

#[test]
fn an_empty_design_input_still_answers_both_halves() {
    let projected = projections(&single(empty_design_input()));
    let result = &projected["results"][0];
    assert_eq!(
        result["library"],
        json!({"devices": {}, "footprints": {}, "symbols": {}})
    );
    assert_eq!(result["design"]["components"], json!([]));
    assert_eq!(result["design"]["nets"], json!([]));
    assert_eq!(result["design"]["pinWires"], Value::Null);
}

#[test]
fn an_empty_batch_is_an_empty_answer() {
    let projected = projections(&request(json!([])));
    assert_eq!(projected["results"], json!([]));
    // Two documents are answered independently, in request order.
    let projected = projections(&request(json!([
        document("pcb0", empty_design_input()),
        document(
            "pcb1",
            design_input(
                json!([]),
                json!([]),
                json!([]),
                json!([library_document(
                    "FOOTPRINT",
                    json!("fp1"),
                    json!([record("META", json!("META"), json!({"title": "R0805"}))]),
                )]),
            ),
        ),
    ])));
    let results = projected["results"]
        .as_array()
        .expect("results is an array");
    assert_eq!(results.len(), 2);
    assert_eq!(results[0]["library"]["footprints"], json!({}));
    assert_eq!(results[1]["library"]["footprints"], json!({"fp1": "R0805"}));
}

// ------------------------------------------------------------ the input teeth

#[test]
fn a_request_the_runner_cannot_carry_out_is_refused_by_name() {
    // A wrong root tag.
    let mut wrong_schema = single(empty_design_input());
    wrong_schema["schema"] = json!("boardwise.canonical-model-input/2");
    assert!(
        refusal(&wrong_schema).contains("unsupported canonical-model input schema"),
        "a wrong root tag is refused by name"
    );

    // Another domain: this version projects three, and a fourth is refused by
    // name rather than silently answered by the declarations projection.
    let mut wrong_domain = single(empty_design_input());
    wrong_domain["domain"] = json!("kicad-nets");
    let message = refusal(&wrong_domain);
    assert!(message.contains("kicad-nets"), "{message}");

    // A repeated queryId.
    let duplicate = request(json!([
        document("pcb0", empty_design_input()),
        document("pcb0", empty_design_input()),
    ]));
    assert!(refusal(&duplicate).contains("queryId"));

    // A field this domain does not read, at each level.
    let mut extra_root = single(empty_design_input());
    extra_root
        .as_object_mut()
        .expect("root is an object")
        .insert("nets".to_owned(), json!([]));
    assert!(refusal(&extra_root).contains("nets"));

    let mut extra_input = empty_design_input();
    extra_input
        .as_object_mut()
        .expect("designInput is an object")
        .insert("devices".to_owned(), json!({}));
    let message = refusal(&single(extra_input));
    assert!(message.contains("devices"), "{message}");

    let extra_record = single(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([{
            "docType": "DEVICE", "uuid": "dev1",
            "records": [{"type": "META", "id": "META", "body": {}, "extra": 1}],
        }]),
    ));
    assert!(refusal(&extra_record).contains("extra"));

    // A library document type this domain does not read.
    let wrong_type = single(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([library_document("SCHEMATIC", json!("s1"), json!([]))]),
    ));
    let message = refusal(&wrong_type);
    assert!(message.contains("SCHEMATIC"), "{message}");

    // A record whose body is not an object.
    let null_body = single(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([library_document(
            "DEVICE",
            json!("dev1"),
            json!([{"type": "META", "id": "META", "body": Value::Null}]),
        )]),
    ));
    assert!(refusal(&null_body).contains("body"));

    // A uuid that is neither a string nor null.
    let bad_uuid = single(design_input(
        json!([]),
        json!([]),
        json!([]),
        json!([library_document("DEVICE", json!(7), json!([]))]),
    ));
    assert!(refusal(&bad_uuid).contains("uuid"));

    // Rows the design half refuses keep their D3 readings here: an empty net
    // string is never a net name, and a mistyped pad names the column.
    let empty_net = single(design_input(
        json!([]),
        json!([{"componentId": "c1", "pinNumber": "1", "net": ""}]),
        json!([]),
        json!([]),
    ));
    assert!(refusal(&empty_net).contains("net"));

    let bad_pad = single(design_input(
        json!([]),
        json!([{"componentId": "c1", "pinNumber": 1, "net": Value::Null}]),
        json!([]),
        json!([]),
    ));
    assert!(refusal(&bad_pad).contains("pinNumber"));

    // The project block is echoed, so it must be an object the model can state.
    let mut bad_project = empty_design_input();
    bad_project["project"] = json!([]);
    assert!(refusal(&single(bad_project)).contains("project"));

    // An identity field is missing.
    let mut missing_identity = single(empty_design_input());
    missing_identity["documents"][0]["identity"]
        .as_object_mut()
        .expect("identity is an object")
        .remove("editVersion");
    assert!(refusal(&missing_identity).contains("editVersion"));

    // The arrays themselves are typed.
    let mut bad_placements = empty_design_input();
    bad_placements["placements"] = json!({});
    assert!(refusal(&single(bad_placements)).contains("placements"));
}

#[test]
fn the_document_ceiling_is_refused_by_name() {
    let documents = |count: usize| {
        let entries: Vec<Value> = (0..count)
            .map(|index| document(&format!("pcb{index}"), empty_design_input()))
            .collect();
        request(Value::Array(entries))
    };
    assert_eq!(PCBDESIGN_DOCUMENT_LIMIT, 4096);
    let at_limit = projections(&documents(PCBDESIGN_DOCUMENT_LIMIT));
    assert_eq!(
        at_limit["results"].as_array().map(Vec::len),
        Some(PCBDESIGN_DOCUMENT_LIMIT)
    );
    let message = refusal(&documents(PCBDESIGN_DOCUMENT_LIMIT + 1));
    assert!(
        message.contains("4097") && message.contains("4096"),
        "{message}"
    );
}

#[test]
fn the_work_item_ceiling_counts_library_records_and_is_refused_before_any_reading() {
    // A record this domain does not read still costs one work item, exactly like
    // a META does: the ceiling is a reading budget, not a row count.
    let row = record("WIRE", Value::Null, json!({}));
    let documents = |count: usize| {
        let records: Vec<Value> = vec![row.clone(); count];
        single(design_input(
            json!([]),
            json!([]),
            json!([]),
            json!([library_document(
                "DEVICE",
                json!("dev1"),
                Value::Array(records)
            )]),
        ))
    };
    assert_eq!(PCBDESIGN_WORK_ITEM_LIMIT, 262_144);
    let at_limit = projections(&documents(PCBDESIGN_WORK_ITEM_LIMIT));
    assert_eq!(at_limit["results"][0]["library"]["devices"], json!({}));
    let message = refusal(&documents(PCBDESIGN_WORK_ITEM_LIMIT + 1));
    assert!(
        message.contains("262145") && message.contains("262144"),
        "{message}"
    );

    // Placements, pads and padNets are added to the same total: one row of any
    // of them on top of a full record budget is already over.
    let placement = json!({"id": "c1", "designator": "R1", "footprint": Value::Null,
                           "deviceId": "", "attrs": {}});
    let pad = json!({"componentId": "c1", "pinNumber": "1", "net": "GND"});
    for (placements, pads, pad_nets) in [
        (json!([placement]), json!([]), json!([])),
        (json!([]), json!([pad]), json!([])),
        (json!([]), json!([]), json!([pad])),
    ] {
        let message = refusal(&single(design_input(
            placements,
            pads,
            pad_nets,
            json!([library_document(
                "DEVICE",
                json!("dev1"),
                Value::Array(vec![row.clone(); PCBDESIGN_WORK_ITEM_LIMIT]),
            )]),
        )));
        assert!(
            message.contains("262145") && message.contains("262144"),
            "{message}"
        );
    }

    // A repeated designator folds to one component, so the ceiling is the only
    // thing that can refuse a table of this size.
    let placements: Vec<Value> = vec![
        json!({"id": "c1", "designator": Value::Null, "footprint": Value::Null,
               "deviceId": "", "attrs": {}});
        2
    ];
    let projected = projections(&single(design_input(
        Value::Array(placements),
        json!([]),
        json!([]),
        json!([]),
    )));
    assert_eq!(
        projected["results"][0]["design"]["components"]
            .as_array()
            .map(Vec::len),
        Some(1)
    );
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
    let body = serde_json::to_vec(&single(empty_design_input())).expect("the request serialises");
    let projected = model_project_json(&body).expect("the model surface answers");
    assert_eq!(projected["domain"], PCBDESIGN_DOMAIN);
    assert_eq!(projected["results"][0]["library"]["devices"], json!({}));

    // The declarations domain still states its own tag and refuses this one's
    // document shape.
    let declarations = json!({
        "schema": PCBDESIGN_INPUT_SCHEMA,
        "domain": "pcb-declarations",
        "documents": [{"queryId": "pcb0", "identity": identity(), "records": []}],
    });
    let projected =
        model_project_json(&serde_json::to_vec(&declarations).expect("the request serialises"))
            .expect("the declarations domain still answers");
    assert_eq!(projected["domain"], "pcb-declarations");

    // A pcb-design request is not answerable by the connectivity domain.
    let connectivity = json!({
        "schema": PCBDESIGN_INPUT_SCHEMA,
        "domain": "pcb-connectivity",
        "documents": [{
            "queryId": "pcb0",
            "identity": identity(),
            "connectivity": {"project": {}, "placements": [], "pads": [], "padNets": [],
                             "devices": {}, "footprints": {}, "symbols": {}},
        }],
    });
    let projected =
        model_project_json(&serde_json::to_vec(&connectivity).expect("the request serialises"))
            .expect("the connectivity domain still answers");
    assert_eq!(projected["domain"], "pcb-connectivity");
}

#[test]
fn the_two_contract_files_state_this_shape_and_nothing_more() {
    let input_schema = contract("pcb-design-input-v1.schema.json");
    let output_schema = contract("pcb-design-v1.schema.json");
    check_schema(&input_schema).expect("the input schema is inside the subset");
    check_schema(&output_schema).expect("the output schema is inside the subset");

    let request = single(design_input(
        json!([{
            "id": "c1", "designator": "R1", "footprint": "fp1", "deviceId": "dev1", "attrs": {},
        }]),
        json!([{"componentId": "c1", "pinNumber": "1", "net": "GND"}]),
        json!([]),
        json!([library_document(
            "DEVICE",
            json!("dev1"),
            json!([record(
                "META",
                json!("META"),
                json!({"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}})
            )]),
        )]),
    ));
    validate_document(&request, &input_schema).expect("the request matches its schema");
    let projected = projections(&request);
    validate_document(&projected, &output_schema).expect("the answer matches its schema");

    // Teeth: a filled provenance field, an extra key and a mistyped library row
    // are all outside the stated shape.
    let mut filled = projected.clone();
    filled["results"][0]["design"]["unprovenNets"] = json!({"GND": "unproven"});
    assert!(
        validate_document(&filled, &output_schema).is_err(),
        "an empty provenance field is stated, not filled"
    );
    let mut extra = projected.clone();
    extra["results"][0]["design"]["components"][0]["pins"][0]["family"] = json!("R");
    assert!(
        validate_document(&extra, &output_schema).is_err(),
        "a pin states number/name/net only"
    );
    let mut mistyped = projected.clone();
    mistyped["results"][0]["library"]["devices"]["dev1"] = json!("10k");
    assert!(
        validate_document(&mistyped, &output_schema).is_err(),
        "a device row is an object, not a bare title"
    );
    let mut wrong_domain = projected;
    wrong_domain["domain"] = json!("pcb-connectivity");
    assert!(validate_document(&wrong_domain, &output_schema).is_err());
}
