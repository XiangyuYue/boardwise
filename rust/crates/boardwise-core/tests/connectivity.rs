//! Contract tests for the canonical model's second domain (621D3):
//! `boardwise-cli model`'s PCB connectivity projection and the two
//! `contracts/json` schemas.
//!
//! These are the assertions the Python `DesignModel` rebuild leans on. A wrong
//! component order changes what `engines.review.run_review` calls the first
//! placement, a lost duplicate folds the wrong part, a pin that never gets its
//! `PAD_NET` net silently disconnects a rule input, a dropped pin name empties
//! `core.architecture.generate_architecture`'s section, and a net built from an
//! orphan pad names a connection the board does not have. The negative cases are
//! the input contract's teeth: a wrong schema tag, a wrong domain, a repeated
//! `queryId`, an unknown field, a mistyped row, a non-ASCII numeric pin number
//! and both ceilings. The schema half validates the two `contracts/json` files
//! with the same `schema::validate_document`/`check_schema` the 540C runner
//! uses — the schemas are a contract file, never a production input.

use boardwise_core::connectivity::{
    CONNECTIVITY_DOCUMENT_LIMIT, CONNECTIVITY_DOMAIN, CONNECTIVITY_INPUT_LIMIT_BYTES,
    CONNECTIVITY_INPUT_SCHEMA, CONNECTIVITY_SCHEMA, CONNECTIVITY_WORK_ITEM_LIMIT, project_document,
    project_json,
};
use boardwise_core::model::{MODEL_DOMAIN, project_json as model_project_json};
use boardwise_core::schema::{check_schema, validate_document};
use serde_json::{Map, Value, json};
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

/// A document identity with nothing derived in it: an empty `boardUuid` and two
/// explicit `null`s, which is the shape a file with no host identity produces.
fn identity() -> Value {
    json!({
        "source": "tests/fixtures/public.epro2",
        "boardUuid": "board-uuid-or-empty",
        "title": Value::Null,
        "editVersion": "4.1.94",
    })
}

/// A connectivity block with the three tables and the three library tables. The
/// caller states each one; nothing is defaulted here, because a missing table
/// and an empty one are different answers.
fn connectivity(
    placements: Value,
    pads: Value,
    pad_nets: Value,
    devices: Value,
    footprints: Value,
    symbols: Value,
) -> Value {
    json!({
        "project": {"title": "synthetic"},
        "placements": placements,
        "pads": pads,
        "padNets": pad_nets,
        "devices": devices,
        "footprints": footprints,
        "symbols": symbols,
    })
}

fn empty_connectivity() -> Value {
    connectivity(
        json!([]),
        json!([]),
        json!([]),
        json!({}),
        json!({}),
        json!({}),
    )
}

fn document(query_id: &str, connectivity: Value) -> Value {
    json!({"queryId": query_id, "identity": identity(), "connectivity": connectivity})
}

fn request(documents: Value) -> Value {
    json!({
        "schema": CONNECTIVITY_INPUT_SCHEMA,
        "domain": CONNECTIVITY_DOMAIN,
        "documents": documents,
    })
}

fn single(connectivity: Value) -> Value {
    request(json!([document("pcb0", connectivity)]))
}

fn projection(payload: &Value) -> Value {
    project_document(payload).expect("the request projects")
}

/// The first document's `design`, which is what every positive case is about.
fn design(payload: &Value) -> Value {
    projection(payload)["results"][0]["design"].clone()
}

fn refusal(payload: &Value) -> String {
    format!(
        "{}",
        project_document(payload).expect_err("the request is refused")
    )
}

fn placement(
    id: &str,
    designator: Value,
    footprint: Value,
    device_id: &str,
    attrs: Value,
) -> Value {
    json!({
        "id": id,
        "designator": designator,
        "footprint": footprint,
        "deviceId": device_id,
        "attrs": attrs,
    })
}

fn pad(component_id: &str, pin_number: &str, net: Value) -> Value {
    json!({"componentId": component_id, "pinNumber": pin_number, "net": net})
}

// --------------------------------------------------------------- the assembly

/// One board exercising every rule at once: attribute cleaning, the props
/// override order, the value/title fallback, the footprint title and its
/// `Origin Footprint` fallback, the SYMBOL pin-name join, pads-then-padNets with
/// a net filled in on the second sighting, and an orphan pad that must produce
/// neither a component nor a net member.
#[test]
fn a_complete_board_assembles_into_components_pins_and_nets() {
    let tables = connectivity(
        json!([
            placement(
                "c1",
                json!("R1"),
                json!("fp1"),
                "dev1",
                json!({"Channel ID": "R1", "Group ID": "G", "Value": "placement"})
            ),
            placement(
                "c2",
                json!("C1"),
                json!("fp-missing"),
                "dev-none",
                json!({"Origin Footprint": " fp-fallback "})
            ),
            placement("c3", json!(null), Value::Null, "", json!({})),
        ]),
        json!([
            pad("c1", "2", json!("GND")),
            pad("c1", "1", Value::Null),
            pad("c2", "1", json!("VBUS")),
            pad("", "7", json!("ORPHAN")),
            pad("c3", "1", Value::Null),
        ]),
        json!([
            // The second sighting of pin 1 fills the null the pad carried.
            pad("c1", "1", json!("+5V")),
            // A pin that no pad instantiated is appended rather than dropped.
            pad("c2", "2", Value::Null),
            // A `PAD_NET` row naming no placement builds nothing either.
            pad("ghost", "1", json!("GHOST")),
        ]),
        json!({
            "dev1": {
                "title": "10k",
                "attributes": {
                    "Value": " 10k ",
                    "Symbol": "sym1",
                    "Supplier Part": "C-1",
                    "Manufacturer": "Yageo",
                    "Manufacturer Part": "RC0805",
                    "Datasheet": "https://example.invalid/rc0805.pdf",
                    "Custom": {"kept": [1, 2]},
                }
            },
            "dev-none": {"title": "", "attributes": {"Value": "null"}},
        }),
        json!({"fp1": "R0805"}),
        json!({"sym1": {"1": "A", "2": "B"}}),
    );
    let design = design(&single(tables));

    let components = design["components"]
        .as_array()
        .expect("components is an array");
    assert_eq!(components.len(), 3);
    assert_eq!(components[0]["designator"], "R1");
    assert_eq!(components[1]["designator"], "C1");
    assert_eq!(
        components[2]["designator"], "c3",
        "a null designator falls back to the id"
    );

    let r1 = &components[0];
    assert_eq!(r1["uid"], "c1");
    assert_eq!(r1["value"], "10k", "clean() trims the DEVICE Value");
    assert_eq!(r1["footprint"], "R0805", "the FOOTPRINT title wins");
    assert_eq!(r1["lcscPart"], "C-1");
    assert_eq!(r1["manufacturer"], "Yageo");
    assert_eq!(r1["mpn"], "RC0805");
    assert_eq!(r1["datasheet"], "https://example.invalid/rc0805.pdf");
    assert_eq!(r1["role"], Value::Null);
    assert_eq!(r1["block"], Value::Null);
    // DEVICE attributes first, the placement's attrs over them, then the four
    // derived keys over both — and a raw container value survives untouched.
    assert_eq!(r1["props"]["Value"], "placement");
    assert_eq!(r1["props"]["Custom"], json!({"kept": [1, 2]}));
    assert_eq!(r1["props"]["Channel ID"], "R1");
    assert_eq!(r1["props"]["Group ID"], "G");
    assert_eq!(r1["props"]["Device"], "dev1");
    assert_eq!(r1["props"]["DeviceTitle"], "10k");
    assert_eq!(r1["props"]["Footprint"], "fp1");
    assert_eq!(r1["props"]["FootprintName"], "R0805");
    assert_eq!(
        r1["pins"],
        json!([
            {"number": "1", "name": "A", "net": "+5V"},
            {"number": "2", "name": "B", "net": "GND"},
        ]),
        "pads first, sorted naturally, and a null net filled in by PAD_NET"
    );

    let c1 = &components[1];
    assert_eq!(c1["uid"], "c2");
    assert_eq!(
        c1["value"], "",
        "an unset Value and an empty title read empty"
    );
    assert_eq!(
        c1["footprint"], "fp-fallback",
        "no FOOTPRINT title falls back"
    );
    assert_eq!(
        c1["props"]["Footprint"], "fp-missing",
        "the uuid is echoed verbatim"
    );
    assert_eq!(c1["props"]["FootprintName"], "fp-fallback");
    assert_eq!(c1["props"]["Device"], "dev-none");
    assert_eq!(c1["props"]["DeviceTitle"], "");
    assert_eq!(
        c1["pins"],
        json!([
            {"number": "1", "name": "", "net": "VBUS"},
            {"number": "2", "name": "", "net": Value::Null},
        ]),
        "a DEVICE the library does not carry names no pin"
    );

    let u1 = &components[2];
    assert_eq!(u1["uid"], "c3");
    assert_eq!(u1["props"]["Device"], "");
    assert_eq!(u1["props"]["Footprint"], "");
    assert_eq!(u1["props"]["FootprintName"], "");
    assert_eq!(
        u1["pins"],
        json!([{"number": "1", "name": "", "net": Value::Null}])
    );

    // Nets are reverse-built from the final components' pins: the orphan pad and
    // the ghost `PAD_NET` row are in none of them, and an unconnected pin is in
    // none either.
    assert_eq!(
        design["nets"],
        json!([
            {"name": "+5V", "pins": [["R1", "1"]]},
            {"name": "GND", "pins": [["R1", "2"]]},
            {"name": "VBUS", "pins": [["C1", "1"]]},
        ])
    );
    assert_eq!(design["raw"], json!({"project": {"title": "synthetic"}}));

    // The five provenance fields are stated empty, not omitted: a single PCB
    // document proves no cross-page or unproven edge and names no pin wire.
    assert_eq!(design["duplicateDesignators"], json!([]));
    assert_eq!(design["crossPageDesignators"], json!({}));
    assert_eq!(design["unprovenNets"], json!({}));
    assert_eq!(design["unprovenReasons"], json!({}));
    assert_eq!(design["pinWires"], Value::Null);
}

/// A repeated designator is a Python dict assignment: **first** position, **last**
/// component — and the net list is built from the survivor, so the folded
/// placement's pins are the last one's.
#[test]
fn a_repeated_designator_keeps_its_first_position_and_its_last_component() {
    let tables = connectivity(
        json!([
            placement(
                "first",
                json!("R9"),
                Value::Null,
                "",
                json!({"Value": "first"})
            ),
            placement("middle", json!("R10"), Value::Null, "", json!({})),
            placement(
                "last",
                json!("R9"),
                Value::Null,
                "",
                json!({"Value": "last"})
            ),
        ]),
        json!([
            pad("first", "1", json!("NET-A")),
            pad("last", "2", json!("NET-B")),
            pad("middle", "1", json!("NET-M")),
        ]),
        json!([]),
        json!({}),
        json!({}),
        json!({}),
    );
    let design = design(&single(tables));
    let components = design["components"]
        .as_array()
        .expect("components is an array");
    let designators: Vec<&str> = components
        .iter()
        .map(|row| row["designator"].as_str().expect("a designator"))
        .collect();
    assert_eq!(designators, ["R9", "R10"], "the first position is kept");

    let r9 = &components[0];
    assert_eq!(r9["uid"], "last", "the last placement is the component");
    assert_eq!(r9["props"]["Value"], "last");
    assert_eq!(
        r9["pins"],
        json!([{"number": "2", "name": "", "net": "NET-B"}])
    );
    // The displaced placement's pin belongs to no component, so its net is gone
    // with it — exactly what the dict assignment does to the Python model.
    assert_eq!(
        design["nets"],
        json!([
            {"name": "NET-B", "pins": [["R9", "2"]]},
            {"name": "NET-M", "pins": [["R10", "1"]]},
        ])
    );
}

/// A repeated pin only fills in a net the first sighting left `null`: a pad that
/// carries a net keeps it, and a `PAD_NET` `null` never un-sets one.
#[test]
fn a_repeated_pin_only_fills_in_a_missing_net() {
    let tables = connectivity(
        json!([placement("c1", json!("R1"), Value::Null, "", json!({}))]),
        json!([
            pad("c1", "1", Value::Null),
            pad("c1", "2", json!("KEPT")),
            pad("c1", "3", Value::Null),
        ]),
        json!([
            pad("c1", "1", json!("FILLED")),
            pad("c1", "2", json!("LOST")),
            pad("c1", "3", Value::Null),
        ]),
        json!({}),
        json!({}),
        json!({}),
    );
    let design = design(&single(tables));
    assert_eq!(
        design["components"][0]["pins"],
        json!([
            {"number": "1", "name": "", "net": "FILLED"},
            {"number": "2", "name": "", "net": "KEPT"},
            {"number": "3", "name": "", "net": Value::Null},
        ])
    );
    assert_eq!(
        design["components"][0]["pins"].as_array().map(Vec::len),
        Some(3)
    );
}

/// `_pin_sort_key`: `int()`-readable numbers first in numeric order (any length,
/// any sign, surrounding whitespace), everything else after in string order, and
/// two numbers with one integer key keep their first sighting.
#[test]
fn pins_sort_naturally_with_arbitrary_length_integers() {
    let numbers = [
        "10",
        "A1",
        " 005 ",
        "100000000000000000000000000001",
        "2",
        "-3",
        "+4",
        "100000000000000000000000000000",
        "1",
        "B",
        "Ω1",
        "+1",
    ];
    let pads: Vec<Value> = numbers
        .iter()
        .map(|number| pad("c1", number, Value::Null))
        .collect();
    let tables = connectivity(
        json!([placement("c1", json!("R1"), Value::Null, "", json!({}))]),
        Value::Array(pads),
        json!([]),
        json!({}),
        json!({}),
        json!({}),
    );
    let design = design(&single(tables));
    let pins = design["components"][0]["pins"]
        .as_array()
        .expect("pins is an array");
    let order: Vec<&str> = pins
        .iter()
        .map(|pin| pin["number"].as_str().expect("a number"))
        .collect();
    assert_eq!(
        order,
        [
            "-3",
            "1",
            "+1",
            "2",
            "+4",
            " 005 ",
            "10",
            "100000000000000000000000000000",
            "100000000000000000000000000001",
            "A1",
            "B",
            "Ω1",
        ],
        "numbers ascending by value, then strings; `1` and `+1` keep first sighting"
    );
}

/// The one corner this side cannot reproduce: a number Python's `int()` reads out
/// of a non-ASCII digit is refused by name rather than silently sorted as text.
#[test]
fn a_non_ascii_numeric_pin_number_is_refused_by_name() {
    let message = refusal(&single(connectivity(
        json!([placement("c1", json!("R1"), Value::Null, "", json!({}))]),
        json!([pad("c1", "١٢٣", Value::Null), pad("c1", "1", Value::Null)]),
        json!([]),
        json!({}),
        json!({}),
        json!({}),
    )));
    assert!(message.contains("non-ASCII"), "{message}");
    assert!(message.contains("int()"), "{message}");

    // The conservative edge, decided by the task book: a No-category character
    // such as `²` is **not** an `int()` digit in Python, so the Python side sorts
    // it as a string. This side has no Unicode numeric table to tell the
    // categories apart, and the contract prefers a named refusal to a silent
    // reorder — so this is refused too, on purpose, and never sorted as text.
    let message = refusal(&single(connectivity(
        json!([placement("c1", json!("R1"), Value::Null, "", json!({}))]),
        json!([pad("c1", "²", Value::Null), pad("c1", "1", Value::Null)]),
        json!([]),
        json!({}),
        json!({}),
        json!({}),
    )));
    assert!(message.contains("non-ASCII"), "{message}");
    assert!(message.contains("²"), "{message}");
}

/// A break anywhere in `placement -> DEVICE -> Symbol -> SYMBOL` keeps `name=""`:
/// a missing device, a DEVICE with no `Symbol`, a `Symbol` naming no table, an
/// empty table, and a table without that pin number.
#[test]
fn a_broken_symbol_join_names_no_pin() {
    let tables = connectivity(
        json!([
            placement("no-device", json!("R1"), Value::Null, "absent", json!({})),
            placement(
                "no-symbol",
                json!("R2"),
                Value::Null,
                "dev-nosym",
                json!({})
            ),
            placement(
                "bad-pointer",
                json!("R3"),
                Value::Null,
                "dev-bad",
                json!({})
            ),
            placement(
                "empty-table",
                json!("R4"),
                Value::Null,
                "dev-empty",
                json!({})
            ),
            placement(
                "unnamed-pin",
                json!("R5"),
                Value::Null,
                "dev-named",
                json!({})
            ),
            placement("named", json!("R6"), Value::Null, "dev-named", json!({})),
        ]),
        json!([
            pad("no-device", "1", Value::Null),
            pad("no-symbol", "1", Value::Null),
            pad("bad-pointer", "1", Value::Null),
            pad("empty-table", "1", Value::Null),
            pad("unnamed-pin", "9", Value::Null),
            pad("named", "1", Value::Null),
        ]),
        json!([]),
        json!({
            "dev-nosym": {"title": "", "attributes": {"Symbol": "null"}},
            "dev-bad": {"title": "", "attributes": {"Symbol": "sym-absent"}},
            "dev-empty": {"title": "", "attributes": {"Symbol": "sym-empty"}},
            "dev-named": {"title": "", "attributes": {"Symbol": " sym1 "}},
        }),
        json!({}),
        json!({"sym-empty": {}, "sym1": {"1": "VIN"}}),
    );
    let design = design(&single(tables));
    let names: Vec<&str> = design["components"]
        .as_array()
        .expect("components is an array")
        .iter()
        .map(|row| row["pins"][0]["name"].as_str().expect("a name"))
        .collect();
    assert_eq!(names, ["", "", "", "", "", "VIN"]);
}

/// An orphan pad — a pad no placement owns — is in no component and in no net.
#[test]
fn an_orphan_pad_forms_no_component_and_no_net() {
    let tables = connectivity(
        json!([]),
        json!([pad("", "1", json!("ORPHAN"))]),
        json!([pad("", "2", json!("ORPHAN"))]),
        json!({}),
        json!({}),
        json!({}),
    );
    let design = design(&single(tables));
    assert_eq!(design["components"], json!([]));
    assert_eq!(design["nets"], json!([]));
    assert_eq!(design["raw"], json!({"project": {"title": "synthetic"}}));
}

/// An empty batch and an empty document are both legal, and they answer
/// differently: no result at all versus one empty design.
#[test]
fn an_empty_batch_answers_empty_and_an_empty_document_answers_an_empty_design() {
    let empty = projection(&request(json!([])));
    assert_eq!(empty["schema"], CONNECTIVITY_SCHEMA);
    assert_eq!(empty["domain"], CONNECTIVITY_DOMAIN);
    assert_eq!(empty["results"], json!([]));

    let design = design(&request(json!([document("pcb0", empty_connectivity())])));
    assert_eq!(design["components"], json!([]));
    assert_eq!(design["nets"], json!([]));
    assert_eq!(design["raw"], json!({"project": {"title": "synthetic"}}));
    assert_eq!(design["pinWires"], Value::Null);
}

/// `clean()`: the five unset literals read as the empty string, a boolean and a
/// number are spelled the way Python's `str()` spells them, and the project block
/// is echoed verbatim with no key added.
#[test]
fn clean_reads_the_unset_literals_and_python_str_spellings() {
    let tables = connectivity(
        json!([
            placement("c1", json!("R1"), Value::Null, "dev1", json!({})),
            placement("c2", json!("R2"), Value::Null, "dev2", json!({})),
            placement("c3", json!("R3"), Value::Null, "dev3", json!({})),
        ]),
        json!([]),
        json!([]),
        json!({
            "dev1": {"title": "T", "attributes": {"Value": "NULL", "Manufacturer": "-"}},
            "dev2": {"title": "T", "attributes": {"Value": "None", "Manufacturer": " - "}},
            "dev3": {"title": "", "attributes": {"Value": 1.5, "Manufacturer": false}},
        }),
        json!({}),
        json!({}),
    );
    let design = design(&single(tables));
    assert_eq!(
        design["components"][0]["value"], "T",
        "NULL falls back to the title"
    );
    assert_eq!(design["components"][0]["manufacturer"], "");
    assert_eq!(design["components"][1]["value"], "T");
    assert_eq!(design["components"][1]["manufacturer"], "");
    assert_eq!(design["components"][2]["value"], "1.5");
    assert_eq!(design["components"][2]["manufacturer"], "False");
}

// --------------------------------------------------------------- the dispatch

/// The `model` surface routes on `domain`: the same root tag answers both
/// projections, and the declarations projection is untouched.
#[test]
fn model_project_json_dispatches_on_the_domain() {
    let body = serde_json::to_vec(&single(empty_connectivity())).expect("a request serializes");
    let projected = model_project_json(&body).expect("the model surface answers");
    assert_eq!(projected["domain"], CONNECTIVITY_DOMAIN);
    assert!(projected["results"][0].get("design").is_some());
    assert!(projected["results"][0].get("declarations").is_none());

    let declarations = json!({
        "schema": CONNECTIVITY_INPUT_SCHEMA,
        "domain": MODEL_DOMAIN,
        "documents": [{
            "queryId": "pcb0",
            "identity": identity(),
            "records": [],
        }],
    });
    let body = serde_json::to_vec(&declarations).expect("a request serializes");
    let projected = model_project_json(&body).expect("the declarations domain still answers");
    assert_eq!(projected["domain"], MODEL_DOMAIN);
    assert_eq!(
        projected["results"][0]["declarations"],
        json!({"layers": [], "stackup": [], "netMeta": []})
    );

    // A third domain is still refused by name, on the same surface.
    let mut wrong = declarations.clone();
    wrong["domain"] = json!("kicad-nets");
    let body = serde_json::to_vec(&wrong).expect("a request serializes");
    let message = format!(
        "{}",
        model_project_json(&body).expect_err("an unknown domain is refused")
    );
    assert!(message.contains("kicad-nets"), "{message}");
}

// ------------------------------------------------------------- the refusals

#[test]
fn the_schema_tag_and_the_domain_are_refused_by_name() {
    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["schema"] = json!("boardwise.canonical-model-input/2");
        payload
    });
    assert!(message.contains("schema"), "{message}");

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["domain"] = json!("pcb-declarations");
        payload
    });
    assert!(message.contains("pcb-declarations"), "{message}");
    assert!(message.contains(CONNECTIVITY_DOMAIN), "{message}");

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["domain"] = json!(7);
        payload
    });
    assert!(message.contains("domain"), "{message}");
}

#[test]
fn a_repeated_or_empty_query_id_is_refused() {
    let message = refusal(&request(json!([
        document("pcb0", empty_connectivity()),
        document("pcb0", empty_connectivity()),
    ])));
    assert!(message.contains("queryId"), "{message}");

    let message = refusal(&request(json!([document("", empty_connectivity())])));
    assert!(message.contains("queryId"), "{message}");
}

#[test]
fn the_identity_is_validated_and_echoed_field_for_field() {
    // A missing field.
    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["identity"]
            .as_object_mut()
            .expect("identity is an object")
            .remove("editVersion");
        payload
    });
    assert!(message.contains("editVersion"), "{message}");

    // A mistyped title: unknown is `null`, never a number.
    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["identity"]["title"] = json!(5);
        payload
    });
    assert!(message.contains("title"), "{message}");

    // An extra key.
    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["identity"]["boardPath"] = json!("x");
        payload
    });
    assert!(message.contains("boardPath"), "{message}");

    // The echoed identity is the request's, character for character.
    let mut payload = single(empty_connectivity());
    payload["documents"][0]["identity"] = json!({
        "source": " /tmp/board.epro2 ",
        "boardUuid": "",
        "title": "t",
        "editVersion": Value::Null,
    });
    let projected = projection(&payload);
    assert_eq!(
        projected["results"][0]["identity"],
        json!({"source": " /tmp/board.epro2 ", "boardUuid": "", "title": "t", "editVersion": Value::Null})
    );
}

#[test]
fn a_missing_or_mistyped_table_is_refused() {
    // `project` is required and is an object.
    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]
            .as_object_mut()
            .expect("connectivity is an object")
            .remove("project");
        payload
    });
    assert!(message.contains("project"), "{message}");
    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]["project"] = json!("oops");
        payload
    });
    assert!(message.contains("project"), "{message}");

    for key in ["placements", "pads", "padNets"] {
        let message = refusal(&{
            let mut payload = single(empty_connectivity());
            payload["documents"][0]["connectivity"][key] = json!({});
            payload
        });
        assert!(message.contains(key), "{message} (array)");
    }
    for key in ["devices", "footprints", "symbols"] {
        let message = refusal(&{
            let mut payload = single(empty_connectivity());
            payload["documents"][0]["connectivity"][key] = json!([]);
            payload
        });
        assert!(message.contains(key), "{message} (object)");
    }
}

#[test]
fn an_unknown_or_mistyped_field_is_refused_by_name() {
    // Unknown keys, at every level of the closed shape.
    let cases: Vec<(&str, Value)> = vec![
        ("documents[0].connectivity.extra", json!(1)),
        ("documents[0].extra", json!(1)),
    ];
    for (path, value) in cases {
        let mut payload = single(empty_connectivity());
        match path {
            "documents[0].extra" => payload["documents"][0]["extra"] = value,
            _ => payload["documents"][0]["connectivity"]["extra"] = value,
        }
        let message = refusal(&payload);
        assert!(message.contains("extra"), "{path}: {message}");
    }

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]["placements"] = json!([{"id": "c1", "designator": "R1", "footprint": null, "deviceId": "",
                    "attrs": {}, "pinCount": 3}]);
        payload
    });
    assert!(message.contains("pinCount"), "{message}");

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]["pads"] =
            json!([{"componentId": "c1", "pinNumber": "1", "net": null, "padId": "p1"}]);
        payload
    });
    assert!(message.contains("padId"), "{message}");

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]["devices"] =
            json!({"dev1": {"title": "", "attributes": {}, "pins": []}});
        payload
    });
    assert!(message.contains("pins"), "{message}");

    // Mistyped rows and tables.
    let broken: Vec<Value> = vec![
        json!({"componentId": "c1", "pinNumber": 1, "net": null}),
        json!({"componentId": "c1", "pinNumber": "1", "net": 5}),
        json!({"componentId": "c1", "pinNumber": null, "net": null}),
        json!({"componentId": "c1", "pinNumber": "1", "net": ""}),
        json!({"componentId": "c1", "net": null}),
        json!("not a pad"),
    ];
    for broken_row in broken {
        let message = refusal(&{
            let mut payload = single(empty_connectivity());
            payload["documents"][0]["connectivity"]["pads"] = json!([broken_row]);
            payload
        });
        assert!(message.contains("pads[0]"), "{message}");
    }

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]["footprints"] = json!({"fp1": 5});
        payload
    });
    assert!(message.contains("footprints"), "{message}");

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]["symbols"] = json!({"sym1": {"1": 2}});
        payload
    });
    assert!(message.contains("symbols"), "{message}");

    let message = refusal(&{
        let mut payload = single(empty_connectivity());
        payload["documents"][0]["connectivity"]["placements"] = json!([{
            "id": "c1", "designator": "R1", "footprint": null, "deviceId": "", "attrs": []
        }]);
        payload
    });
    assert!(message.contains("attrs"), "{message}");

    // A container library attribute has no `clean` reading: refused, not
    // spelled out in a dialect that would silently disagree with Python.
    let message = refusal(&single(connectivity(
        json!([placement("c1", json!("R1"), Value::Null, "dev1", json!({}))]),
        json!([]),
        json!([]),
        json!({"dev1": {"title": "", "attributes": {"Value": ["10k"]}}}),
        json!({}),
        json!({}),
    )));
    assert!(message.contains("clean reading"), "{message}");
}

// ------------------------------------------------------------------ ceilings

#[test]
fn the_document_ceiling_is_a_ceiling_and_not_a_floor() {
    let documents = |count: usize| {
        let entries: Vec<Value> = (0..count)
            .map(|index| document(&format!("pcb{index}"), empty_connectivity()))
            .collect();
        request(Value::Array(entries))
    };
    assert_eq!(CONNECTIVITY_DOCUMENT_LIMIT, 4096);
    let at_limit = projection(&documents(CONNECTIVITY_DOCUMENT_LIMIT));
    assert_eq!(
        at_limit["results"].as_array().map(Vec::len),
        Some(CONNECTIVITY_DOCUMENT_LIMIT)
    );
    let message = refusal(&documents(CONNECTIVITY_DOCUMENT_LIMIT + 1));
    assert!(
        message.contains("4097") && message.contains("4096"),
        "{message}"
    );
}

#[test]
fn the_work_item_ceiling_is_refused_before_any_row_is_read() {
    let footprints = |count: usize| {
        let mut table = Map::new();
        for index in 0..count {
            table.insert(format!("fp{index}"), json!("T"));
        }
        Value::Object(table)
    };
    assert_eq!(CONNECTIVITY_WORK_ITEM_LIMIT, 262_144);
    // Symbol pin-name entries count too, so a table of exactly the ceiling is
    // answered and one entry more is refused.
    let at_limit = single(connectivity(
        json!([]),
        json!([]),
        json!([]),
        json!({}),
        footprints(CONNECTIVITY_WORK_ITEM_LIMIT),
        json!({}),
    ));
    let projected = projection(&at_limit);
    assert_eq!(projected["results"][0]["design"]["components"], json!([]));

    let message = refusal(&single(connectivity(
        json!([]),
        json!([]),
        json!([]),
        json!({}),
        footprints(CONNECTIVITY_WORK_ITEM_LIMIT + 1),
        json!({}),
    )));
    assert!(
        message.contains("262145") && message.contains("262144"),
        "{message}"
    );

    // One symbol uuid plus its pin-name entries is counted as `1 + entries`.
    let mut table = Map::new();
    for index in 0..CONNECTIVITY_WORK_ITEM_LIMIT {
        table.insert(index.to_string(), json!("N"));
    }
    let message = refusal(&single(connectivity(
        json!([]),
        json!([]),
        json!([]),
        json!({}),
        json!({}),
        json!({"sym1": Value::Object(table)}),
    )));
    assert!(message.contains("262145"), "{message}");
}

#[test]
fn the_byte_ceiling_refuses_the_body_whole() {
    let over = vec![b' '; CONNECTIVITY_INPUT_LIMIT_BYTES + 1];
    let message = format!(
        "{}",
        project_json(&over).expect_err("an oversized body is refused")
    );
    assert!(message.contains("over the"), "{message}");
    // At the ceiling the size gate is satisfied; the body is still not JSON,
    // which is how the test tells the two gates apart.
    let at = vec![b' '; CONNECTIVITY_INPUT_LIMIT_BYTES];
    let message = format!(
        "{}",
        project_json(&at).expect_err("whitespace is not a document")
    );
    assert!(!message.contains("over the"), "{message}");
}

// -------------------------------------------------------------- the schemas

#[test]
fn both_contract_schemas_state_the_documents_this_runner_writes() {
    let input_schema = contract("pcb-connectivity-input-v1.schema.json");
    let output_schema = contract("pcb-connectivity-v1.schema.json");
    check_schema(&input_schema).expect("the input schema is inside the declared subset");
    check_schema(&output_schema).expect("the output schema is inside the declared subset");

    let payload = single(connectivity(
        json!([placement(
            "c1",
            json!("R1"),
            json!("fp1"),
            "dev1",
            json!({"Channel ID": "R1"})
        )]),
        json!([pad("c1", "1", json!("GND")), pad("c1", "2", Value::Null)]),
        json!([pad("c1", "2", json!("+5V"))]),
        json!({"dev1": {"title": "10k", "attributes": {"Value": "10k", "Symbol": "sym1"}}}),
        json!({"fp1": "R0805"}),
        json!({"sym1": {"1": "A", "2": "B"}}),
    ));
    validate_document(&payload, &input_schema).expect("the input schema accepts a real request");
    let mut empty = request(json!([]));
    validate_document(&empty, &input_schema).expect("an empty batch is legal");
    empty = single(empty_connectivity());
    validate_document(&empty, &input_schema).expect("an empty document is legal");

    let projected = projection(&payload);
    validate_document(&projected, &output_schema)
        .expect("the output schema accepts what this runner writes");
    validate_document(&projection(&request(json!([]))), &output_schema)
        .expect("an empty batch is a legal answer");

    // The input schema's teeth: the closed shape and the domain tag.
    let message = format!(
        "{:?}",
        validate_document(
            &{
                let mut wrong = payload.clone();
                wrong["domain"] = json!("pcb-declarations");
                wrong
            },
            &input_schema
        )
        .expect_err("a foreign domain is refused")
    );
    assert!(message.contains("domain"), "{message}");
    validate_document(
        &{
            let mut extra = payload.clone();
            extra["documents"][0]["connectivity"]["nets"] = json!([]);
            extra
        },
        &input_schema,
    )
    .expect_err("an unknown table is refused");
    validate_document(
        &{
            let mut missing = payload.clone();
            missing["documents"][0]["connectivity"]
                .as_object_mut()
                .expect("connectivity is an object")
                .remove("padNets");
            missing
        },
        &input_schema,
    )
    .expect_err("a missing table is refused");

    // The output schema's teeth: the provenance fields must stay empty, and the
    // one raw key is the project. Python refuses a response that fills any of
    // them; this side can only ever write the empty ones.
    for (field, filled) in [
        ("duplicateDesignators", json!(["R1"])),
        ("crossPageDesignators", json!({"R1": ["p1"]})),
        ("unprovenNets", json!({"GND": ["p1"]})),
        ("unprovenReasons", json!({"GND": "welded-by-name"})),
        ("pinWires", json!({})),
    ] {
        let mut tampered = projected.clone();
        tampered["results"][0]["design"][field] = filled;
        validate_document(&tampered, &output_schema)
            .expect_err("a filled provenance field is refused by the schema");
    }
    let mut extra_raw = projected.clone();
    extra_raw["results"][0]["design"]["raw"]["schema"] = json!("boardwise.design/1");
    validate_document(&extra_raw, &output_schema)
        .expect_err("a raw key this reading never wrote is refused");

    // `role`/`block` are reserved intent metadata this reading never fills, so
    // they are stated **null only** — a string here would claim a value the
    // producer cannot have measured.
    for field in ["role", "block"] {
        let mut claimed = projected.clone();
        claimed["results"][0]["design"]["components"][0][field] = json!("measured");
        validate_document(&claimed, &output_schema)
            .expect_err(&format!("a non-null {field} is refused"));
    }
    // A pin's net is a name or `null`; the empty string is neither, and a net
    // row's name is never empty. Both are stated as `minLength: 1`.
    let mut empty_pin_net = projected.clone();
    empty_pin_net["results"][0]["design"]["components"][0]["pins"][0]["net"] = json!("");
    validate_document(&empty_pin_net, &output_schema).expect_err("an empty pin net is refused");
    let mut empty_net_name = projected.clone();
    empty_net_name["results"][0]["design"]["nets"][0]["name"] = json!("");
    validate_document(&empty_net_name, &output_schema).expect_err("an empty net name is refused");
    // ... while the two values this runner does write stay legal.
    let mut null_pin_net = projected.clone();
    null_pin_net["results"][0]["design"]["components"][0]["pins"][1]["net"] = Value::Null;
    validate_document(&null_pin_net, &output_schema).expect("an unconnected pin states null");
    let mut null_metadata = projected.clone();
    null_metadata["results"][0]["design"]["components"][0]["role"] = Value::Null;
    null_metadata["results"][0]["design"]["components"][0]["block"] = Value::Null;
    validate_document(&null_metadata, &output_schema).expect("null role/block are legal");

    // The request's `net` is a name or an explicit null; the schema cannot state
    // that an empty name is not one, and the runner refuses it — the test above
    // pins that arm, this one pins the schema's own.
    validate_document(
        &{
            let mut named = payload.clone();
            named["documents"][0]["connectivity"]["pads"][0]["net"] = json!("GND");
            named
        },
        &input_schema,
    )
    .expect("a named net is legal");
}
