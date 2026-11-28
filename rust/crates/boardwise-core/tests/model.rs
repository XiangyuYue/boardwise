//! Contract tests for the canonical model's first domain (621D2):
//! `boardwise-cli model`'s projection and the two `contracts/json` schemas.
//!
//! These are the assertions the consumers lean on. `core.highspeed.identify_diff_pairs`
//! reads `netMeta` and `core.measure.read_stackup` reads `layers`/`stackup`, so a
//! wrong position, a lost duplicate's last value, an unstable `zIndex` sort or a
//! `0.0` dielectric is a wrong board, not a cosmetic difference. The negative
//! cases are the input contract's teeth: a wrong schema tag, a wrong domain, a
//! repeated `queryId`, an unknown field, a mistyped key, a duplicate id and both
//! ceilings. The schema half validates the two `contracts/json` files with the same
//! `schema::validate_document`/`check_schema` the 540C runner uses — the schemas
//! are a contract file, never a production input.

use boardwise_core::model::{
    MODEL_DOMAIN, MODEL_INPUT_LIMIT_BYTES, MODEL_INPUT_SCHEMA, MODEL_SCHEMA, project_document,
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

fn document(query_id: &str, records: Value) -> Value {
    json!({"queryId": query_id, "identity": identity(), "records": records})
}

fn request(documents: Value) -> Value {
    json!({
        "schema": MODEL_INPUT_SCHEMA,
        "domain": MODEL_DOMAIN,
        "documents": documents,
    })
}

fn records(text: &str) -> Value {
    serde_json::from_str(&format!("[{text}]")).expect("the test's record list is JSON")
}

fn one(query_id: &str, text: &str) -> Value {
    request(json!([document(query_id, records(text))]))
}

fn declarations(records_text: &str) -> Value {
    let projected = project_document(&one("pcb0", records_text)).expect("the records project");
    projected["results"][0]["declarations"].clone()
}

fn refusal(value: &Value) -> String {
    format!(
        "{}",
        project_document(value).expect_err("the request must be refused")
    )
}

// ------------------------------------------------------------------- positive

/// The whole contract in one board: three tables, every nullable column, and the
/// identity echoed back field for field.
#[test]
fn a_full_synthetic_board_projects_layers_stackup_and_net_meta() {
    let input = one(
        "pcb0",
        r#"{"kind":"layer","key":1,"body":{"layerName":"Top Layer","layerType":"TOP"}},
           {"kind":"layer","key":2,"body":{"layerName":"Bottom Layer","layerType":"BOTTOM"}},
           {"kind":"stackup","key":15,"body":{"zIndex":1002,"material":"内层铜厚","thickness":0.598,"permittivity":0,"lossTangent":null}},
           {"kind":"stackup","key":1,"body":{"zIndex":1000,"material":"外层铜厚1oz","thickness":1.378,"permittivity":4.5,"lossTangent":0.02}},
           {"kind":"net","key":"D+","body":{"differentialName":"DP1","isPositiveNet":false,"equalLengthGroupName":null}},
           {"kind":"net","key":"D-","body":{"differentialName":"DP1","isPositiveNet":true,"equalLengthGroupName":null}}"#,
    );
    let projected = project_document(&input).expect("the board projects");
    assert_eq!(projected["schema"], MODEL_SCHEMA);
    assert_eq!(projected["domain"], MODEL_DOMAIN);
    let results = projected["results"]
        .as_array()
        .expect("results is an array");
    assert_eq!(results.len(), 1);
    assert_eq!(results[0]["queryId"], "pcb0");
    assert_eq!(
        results[0]["identity"], input["documents"][0]["identity"],
        "identity is echoed verbatim"
    );

    let declarations = &results[0]["declarations"];
    let layers = declarations["layers"].as_array().expect("layers");
    assert_eq!(layers.len(), 2);
    assert_eq!(
        layers[0],
        json!({"layerId": 1, "name": "Top Layer", "layerType": "TOP"})
    );
    assert_eq!(
        layers[1],
        json!({"layerId": 2, "name": "Bottom Layer", "layerType": "BOTTOM"})
    );
    assert_eq!(
        layers[0]["layerId"].as_i64(),
        Some(1),
        "a layer id stays an integer, never a string"
    );

    // The stackup comes back sorted by zIndex: the file states 1002 before 1000.
    let stackup = declarations["stackup"].as_array().expect("stackup");
    assert_eq!(stackup.len(), 2);
    assert_eq!(stackup[0]["layerId"], 1);
    assert_eq!(stackup[0]["zIndex"], 1000);
    assert_eq!(stackup[0]["material"], "外层铜厚1oz");
    assert_eq!(stackup[0]["thickness"], json!(1.378));
    assert_eq!(stackup[0]["permittivity"], json!(4.5));
    assert_eq!(stackup[0]["lossTangent"], json!(0.02));
    assert_eq!(stackup[1]["layerId"], 15);
    assert_eq!(stackup[1]["zIndex"], 1002);
    assert_eq!(stackup[1]["thickness"], json!(0.598));
    assert_eq!(
        stackup[1]["permittivity"],
        Value::Null,
        "a zero permittivity is 「未声明」, never 0.0"
    );
    assert_eq!(stackup[1]["lossTangent"], Value::Null);

    let net_meta = declarations["netMeta"].as_array().expect("netMeta");
    assert_eq!(net_meta.len(), 2);
    assert_eq!(
        net_meta[0],
        json!({
            "name": "D+",
            "diffPair": "DP1",
            "diffPositive": false,
            "equalLengthGroup": Value::Null,
            "netClass": Value::Null,
            "declaredDiffWidth": Value::Null,
            "declaredDiffGap": Value::Null,
        })
    );
    assert_eq!(net_meta[1]["name"], "D-");
    assert_eq!(net_meta[1]["diffPositive"], true);
    // The EasyEDA-only columns are always null in this domain.
    for row in net_meta {
        assert_eq!(row["netClass"], Value::Null);
        assert_eq!(row["declaredDiffWidth"], Value::Null);
        assert_eq!(row["declaredDiffGap"], Value::Null);
    }
}

/// `layers`/`netMeta` are Python dicts: a repeated key keeps the **first**
/// position and the **last** value. A mutation that updates in place at the last
/// position (or keeps the first value) is exactly what this test catches.
#[test]
fn duplicate_declarations_keep_the_first_position_and_the_last_value() {
    let declarations = declarations(
        r#"{"kind":"layer","key":7,"body":{"layerName":"first","layerType":"TOP"}},
           {"kind":"layer","key":3,"body":{"layerName":"three","layerType":"TOP"}},
           {"kind":"layer","key":7,"body":{"layerName":"last","layerType":"BOTTOM"}},
           {"kind":"net","key":"GND","body":{"differentialName":"G1"}},
           {"kind":"net","key":"VCC","body":{"differentialName":"V1"}},
           {"kind":"net","key":"GND","body":{"differentialName":"G2","isPositiveNet":true}}"#,
    );
    let layers = declarations["layers"].as_array().expect("layers");
    assert_eq!(layers.len(), 2, "a repeated id is one row, not two");
    assert_eq!(layers[0]["layerId"], 7, "the first position is kept");
    assert_eq!(layers[0]["name"], "last", "the last value wins");
    assert_eq!(layers[0]["layerType"], "BOTTOM");
    assert_eq!(layers[1]["layerId"], 3);

    let net_meta = declarations["netMeta"].as_array().expect("netMeta");
    assert_eq!(net_meta.len(), 2);
    assert_eq!(net_meta[0]["name"], "GND");
    assert_eq!(net_meta[0]["diffPair"], "G2");
    assert_eq!(net_meta[0]["diffPositive"], true);
    assert_eq!(net_meta[1]["name"], "VCC");
}

/// `stackup` is a list stably sorted by `zIndex`: two rows at one `zIndex` keep
/// file order, and the magnitude of the scale means nothing (the legacy fixture
/// 4/5/6 sorts the same way as the modern 1000/1002/1004).
#[test]
fn stackup_is_stably_sorted_by_zindex() {
    let declarations = declarations(
        r#"{"kind":"stackup","key":16,"body":{"zIndex":1004}},
           {"kind":"stackup","key":361,"body":{"zIndex":1002}},
           {"kind":"stackup","key":362,"body":{"zIndex":1002}},
           {"kind":"stackup","key":1,"body":{"zIndex":1000}},
           {"kind":"stackup","key":363,"body":{"zIndex":1002}}"#,
    );
    let stackup = declarations["stackup"].as_array().expect("stackup");
    let ordered: Vec<i64> = stackup
        .iter()
        .map(|row| row["layerId"].as_i64().expect("layerId"))
        .collect();
    assert_eq!(
        ordered,
        [1, 361, 362, 363, 16],
        "ascending zIndex, and the three rows at 1002 keep file order"
    );
    let z: Vec<i64> = stackup
        .iter()
        .map(|row| row["zIndex"].as_i64().expect("zIndex"))
        .collect();
    assert_eq!(z, [1000, 1002, 1002, 1002, 1004]);
}

/// A document with no record is three empty tables, not a missing answer; an
/// empty request carries no document and no result.
#[test]
fn an_empty_document_states_three_empty_tables_and_an_empty_request_is_empty() {
    let projected = project_document(&one("pcb0", "")).expect("an empty document projects");
    assert_eq!(projected["results"].as_array().map(Vec::len), Some(1));
    for table in ["layers", "stackup", "netMeta"] {
        assert_eq!(
            projected["results"][0]["declarations"][table],
            json!([]),
            "{table} is stated and empty"
        );
    }

    let empty = project_document(&request(json!([]))).expect("an empty request projects");
    assert_eq!(empty["schema"], MODEL_SCHEMA);
    assert_eq!(empty["results"], json!([]));
}

/// One document per `queryId`, answered in the request's order — and no document
/// ever borrows the next one's declarations.
#[test]
fn results_answer_in_request_order_and_never_mix_documents() {
    let input = request(json!([
        document(
            "board-a",
            records(r#"{"kind":"layer","key":1,"body":{"layerName":"A","layerType":"TOP"}}"#)
        ),
        document("board-b", records("")),
        document(
            "board-c",
            records(r#"{"kind":"net","key":"N1","body":{"differentialName":"DP9"}}"#)
        ),
    ]));
    let projected = project_document(&input).expect("three documents project");
    let results = projected["results"].as_array().expect("results");
    let ids: Vec<&str> = results
        .iter()
        .map(|row| row["queryId"].as_str().expect("queryId"))
        .collect();
    assert_eq!(ids, ["board-a", "board-b", "board-c"]);
    assert_eq!(
        results[0]["declarations"]["layers"]
            .as_array()
            .map(Vec::len),
        Some(1)
    );
    assert_eq!(results[1]["declarations"]["layers"], json!([]));
    assert_eq!(
        results[2]["declarations"]["netMeta"]
            .as_array()
            .map(Vec::len),
        Some(1)
    );
}

// ------------------------------------------------------------ the python reads

/// `_positive_or_none`: a zero or a negative Er/Df is 「未声明」 and lands `null`,
/// never `0.0`; a declared positive value is kept as a number.
#[test]
fn a_non_positive_dielectric_is_null_and_a_positive_one_is_a_number() {
    let declarations = declarations(
        r#"{"kind":"stackup","key":1,"body":{"zIndex":4,"permittivity":0,"lossTangent":0}},
           {"kind":"stackup","key":2,"body":{"zIndex":5,"permittivity":-1.5,"lossTangent":-0.0}},
           {"kind":"stackup","key":3,"body":{"zIndex":6,"permittivity":4.5,"lossTangent":0.02}},
           {"kind":"stackup","key":4,"body":{"zIndex":7}},
           {"kind":"stackup","key":5,"body":{"zIndex":8,"permittivity":"3.2","lossTangent":null}}"#,
    );
    let stackup = declarations["stackup"].as_array().expect("stackup");
    for index in [0, 1, 3] {
        let row = &stackup[index];
        assert_eq!(
            row["permittivity"],
            Value::Null,
            "row {index}: a non-positive Er is null: {row}"
        );
        assert_eq!(
            row["lossTangent"],
            Value::Null,
            "row {index}: a non-positive Df is null: {row}"
        );
    }
    assert_eq!(stackup[2]["permittivity"], json!(4.5));
    assert_eq!(stackup[2]["lossTangent"], json!(0.02));
    // `_as_float` reads a numeric string; `_positive_or_none` then keeps it.
    assert_eq!(stackup[4]["permittivity"], json!(3.2));
}

/// `_net_name` and `_bool_or_none`: a blank name is `null`, a name is stripped,
/// and `diffPositive` is only ever a real JSON bool — the string `"false"` must
/// not become `true`.
#[test]
fn net_names_strip_and_diff_positive_is_never_coerced() {
    let declarations = declarations(
        r#"{"kind":"net","key":"A","body":{"differentialName":"  DP1  ","isPositiveNet":"false","equalLengthGroupName":"  "}},
           {"kind":"net","key":"B","body":{"differentialName":"","isPositiveNet":0,"equalLengthGroupName":"L1"}},
           {"kind":"net","key":"C","body":{"differentialName":null,"isPositiveNet":null}},
           {"kind":"net","key":"D","body":{}}"#,
    );
    let net_meta = declarations["netMeta"].as_array().expect("netMeta");
    assert_eq!(
        net_meta.len(),
        4,
        "an empty body object still declares a row"
    );
    assert_eq!(net_meta[0]["diffPair"], "DP1");
    assert_eq!(
        net_meta[0]["diffPositive"],
        Value::Null,
        "the string \"false\" is 未声明, never true"
    );
    assert_eq!(net_meta[0]["equalLengthGroup"], Value::Null);
    assert_eq!(net_meta[1]["diffPair"], Value::Null);
    assert_eq!(net_meta[1]["diffPositive"], Value::Null);
    assert_eq!(net_meta[1]["equalLengthGroup"], "L1");
    assert_eq!(net_meta[2]["diffPair"], Value::Null);
    assert_eq!(net_meta[3]["diffPair"], Value::Null);
}

/// `body` is **required and must be an object**. The empty body the Python walk
/// skips never reaches this surface: `core.modeljson`'s record projection drops it
/// before the request is built, so a missing or null body here is a request this
/// domain cannot express — not a quiet 「declares nothing」.
#[test]
fn a_record_without_an_object_body_is_refused() {
    for text in [
        r#"{"kind":"layer","key":1,"body":null}"#,
        r#"{"kind":"layer","key":1}"#,
        r#"{"kind":"stackup","key":2,"body":null}"#,
        r#"{"kind":"stackup","key":2}"#,
        r#"{"kind":"net","key":"GND","body":null}"#,
        r#"{"kind":"net","key":"GND"}"#,
    ] {
        let message = refusal(&one("pcb0", text));
        assert!(
            message.contains("body"),
            "a missing/null body is a BAD_REQUEST: {text} → {message}"
        );
    }
}

// ---------------------------------------------------------------- the refusals

#[test]
fn the_root_and_document_shapes_are_closed() {
    let good = one("pcb0", "");

    let mut wrong_schema = good.clone();
    wrong_schema["schema"] = json!("boardwise.canonical-model-input/2");
    assert!(refusal(&wrong_schema).contains("schema"));

    let mut missing_domain = good.clone();
    missing_domain
        .as_object_mut()
        .expect("object")
        .remove("domain");
    assert!(refusal(&missing_domain).contains("domain"));

    let mut wrong_domain = good.clone();
    wrong_domain["domain"] = json!("kicad-nets");
    let message = refusal(&wrong_domain);
    assert!(
        message.contains("kicad-nets") && message.contains(MODEL_DOMAIN),
        "a wrong domain is refused by name: {message}"
    );

    let mut extra_root = good.clone();
    extra_root["extra"] = json!(1);
    assert!(refusal(&extra_root).contains("extra"));

    let mut extra_document = good.clone();
    extra_document["documents"][0]["boardName"] = json!("PCB1");
    assert!(refusal(&extra_document).contains("boardName"));

    let mut extra_record = one(
        "pcb0",
        r#"{"kind":"layer","key":1,"body":{},"layerName":"Top"}"#,
    );
    assert!(refusal(&extra_record).contains("layerName"));
    extra_record = good.clone();
    assert!(project_document(&extra_record).is_ok());

    let unknown_kind = one("pcb0", r#"{"kind":"pad","key":1,"body":{}}"#);
    assert!(refusal(&unknown_kind).contains("pad"));

    let missing_kind = one("pcb0", r#"{"key":1,"body":{}}"#);
    assert!(refusal(&missing_kind).contains("kind"));
}

#[test]
fn query_ids_are_non_empty_and_unique() {
    let empty = request(json!([document("", records(""))]));
    assert!(refusal(&empty).contains("queryId"));

    let repeated = request(json!([
        document("pcb0", records("")),
        document("pcb0", records("")),
    ]));
    let message = refusal(&repeated);
    assert!(
        message.contains("pcb0") && message.contains("unique"),
        "a duplicate queryId is refused by name: {message}"
    );

    // Case-sensitive, like the Python surface: `PCB0` is another id.
    let cased = request(json!([
        document("pcb0", records("")),
        document("PCB0", records("")),
    ]));
    assert!(project_document(&cased).is_ok());
}

#[test]
fn a_key_is_typed_by_its_kind_and_a_boolean_is_never_an_integer() {
    for text in [
        r#"{"kind":"layer","key":"1","body":{}}"#,
        r#"{"kind":"stackup","key":1.5,"body":{}}"#,
        r#"{"kind":"layer","key":true,"body":{}}"#,
        r#"{"kind":"layer","key":null,"body":{}}"#,
    ] {
        let message = refusal(&one("pcb0", text));
        assert!(message.contains("key"), "refused key: {text} → {message}");
    }
    for text in [
        r#"{"kind":"net","key":1,"body":{}}"#,
        r#"{"kind":"net","key":"","body":{}}"#,
        r#"{"kind":"net","key":null,"body":{}}"#,
    ] {
        let message = refusal(&one("pcb0", text));
        assert!(
            message.contains("non-empty JSON string"),
            "refused net key: {text} → {message}"
        );
    }
}

/// A body that is there must be the raw record object. A scalar, a list or a
/// string in that position is a request this domain cannot express.
#[test]
fn a_body_must_be_an_object_when_it_is_stated() {
    for text in [
        r#"{"kind":"layer","key":1,"body":[]}"#,
        r#"{"kind":"layer","key":1,"body":"layerName"}"#,
        r#"{"kind":"layer","key":1,"body":5}"#,
    ] {
        let message = refusal(&one("pcb0", text));
        assert!(message.contains("body"), "refused body: {text} → {message}");
    }
}

/// `identity` is the request's own statement: all four fields, `null` where the
/// file stated nothing, and no derived value.
#[test]
fn identity_is_required_and_echoed_field_for_field() {
    let base = one("pcb0", "");
    assert_eq!(
        project_document(&base).expect("projects")["results"][0]["identity"],
        base["documents"][0]["identity"]
    );

    for key in ["source", "boardUuid", "title", "editVersion"] {
        let mut missing = base.clone();
        missing["documents"][0]["identity"]
            .as_object_mut()
            .expect("identity")
            .remove(key);
        assert!(
            refusal(&missing).contains(key),
            "a missing {key} is refused"
        );
    }

    let mut bad_title = base.clone();
    bad_title["documents"][0]["identity"]["title"] = json!(0);
    assert!(
        refusal(&bad_title).contains("title"),
        "an unknown title is null, never a zero"
    );

    let mut extra = base.clone();
    extra["documents"][0]["identity"]["page"] = json!("PCB1");
    assert!(refusal(&extra).contains("page"));

    let mut board = base.clone();
    board["documents"][0]["identity"]["boardUuid"] = json!("");
    assert!(
        project_document(&board).is_ok(),
        "an empty boardUuid is the legal 「no host identity」"
    );
}

/// The finite rule: a number with no finite reading is refused, never written as
/// `Infinity`.
#[test]
fn a_number_with_no_finite_reading_is_refused() {
    let inf = b"{\"schema\":\"boardwise.canonical-model-input/1\",\"domain\":\"pcb-declarations\",\
        \"documents\":[{\"queryId\":\"p\",\"identity\":{\"source\":\"s\",\"boardUuid\":\"\",\
        \"title\":null,\"editVersion\":null},\"records\":[{\"kind\":\"stackup\",\"key\":1,\
        \"body\":{\"thickness\":1e999}}]}]}";
    let message = format!(
        "{}",
        project_json(inf).expect_err("a non-finite literal is refused")
    );
    assert!(
        message.contains("finite") || message.contains("1e999"),
        "{message}"
    );

    let text_infinity = one(
        "pcb0",
        r#"{"kind":"stackup","key":1,"body":{"thickness":"inf"}}"#,
    );
    let message = refusal(&text_infinity);
    assert!(message.contains("finite"), "{message}");
}

// ------------------------------------------------------------------- ceilings

#[test]
fn the_document_ceiling_is_a_ceiling_and_not_a_floor() {
    let documents = |count: usize| {
        let entries: Vec<Value> = (0..count)
            .map(|index| document(&format!("pcb{index}"), json!([])))
            .collect();
        request(Value::Array(entries))
    };
    let at_limit = project_document(&documents(4096)).expect("4096 documents are answered");
    assert_eq!(at_limit["results"].as_array().map(Vec::len), Some(4096));

    let message = refusal(&documents(4097));
    assert!(
        message.contains("4097") && message.contains("4096"),
        "{message}"
    );
}

#[test]
fn the_record_ceiling_is_refused_before_any_record_is_read() {
    let record = json!({"kind": "net", "key": "N1", "body": {}});
    let over = vec![record; 262_145];
    let message = refusal(&request(json!([document("pcb0", Value::Array(over))])));
    assert!(
        message.contains("262145") && message.contains("262144"),
        "{message}"
    );
}

#[test]
fn the_byte_ceiling_refuses_the_body_whole() {
    let over = vec![b' '; MODEL_INPUT_LIMIT_BYTES + 1];
    let message = format!(
        "{}",
        project_json(&over).expect_err("an oversized body is refused")
    );
    assert!(message.contains("over the"), "{message}");
    // A body at the ceiling is not refused *for its size*; it is still not JSON,
    // which is how the test tells the two gates apart.
    let at = vec![b' '; MODEL_INPUT_LIMIT_BYTES];
    let message = format!(
        "{}",
        project_json(&at).expect_err("whitespace is not a document")
    );
    assert!(!message.contains("over the"), "{message}");
}

// ----------------------------------------------------------------- the schemas

/// Both contract files pass the 540C pre-check and accept the documents this
/// module writes: a hand-written request, and this module's own projection.
#[test]
fn the_contract_schemas_accept_a_well_formed_request_and_projection() {
    let input_schema = contract("canonical-model-input-v1.schema.json");
    let output_schema = contract("pcb-declarations-v1.schema.json");
    check_schema(&input_schema).expect("the input schema is inside the declared subset");
    check_schema(&output_schema).expect("the output schema is inside the declared subset");

    let input = one(
        "pcb0",
        r#"{"kind":"layer","key":1,"body":{"layerName":"Top Layer","layerType":"TOP"}},
           {"kind":"stackup","key":15,"body":{"zIndex":1002,"material":"内层铜厚","thickness":0.598,"permittivity":0,"lossTangent":null}},
           {"kind":"net","key":"D+","body":{"differentialName":"DP1","isPositiveNet":false,"equalLengthGroupName":null}}"#,
    );
    validate_document(&input, &input_schema).expect("the input schema accepts a real request");
    let projected = project_document(&input).expect("it projects");
    validate_document(&projected, &output_schema)
        .expect("the output schema accepts this module's own projection");
    // An empty request and an empty document are legal documents for both files.
    let empty = request(json!([]));
    validate_document(&empty, &input_schema).expect("an empty request is legal");
    validate_document(
        &project_document(&empty).expect("it projects"),
        &output_schema,
    )
    .expect("an empty projection is legal");
}

/// The schema's own teeth: the same refusals the runner makes, stated where a
/// Python side can read them without running Rust.
#[test]
fn the_contract_schemas_refuse_the_shapes_the_runner_refuses() {
    let input_schema = contract("canonical-model-input-v1.schema.json");
    let good = one("pcb0", r#"{"kind":"net","key":"D+","body":{}}"#);
    validate_document(&good, &input_schema).expect("the positive control");

    let mut wrong_domain = good.clone();
    wrong_domain["domain"] = json!("kicad-nets");
    assert!(
        validate_document(&wrong_domain, &input_schema).is_err(),
        "the domain is an enum"
    );

    let mut wrong_kind = good.clone();
    wrong_kind["documents"][0]["records"][0]["kind"] = json!("pad");
    assert!(validate_document(&wrong_kind, &input_schema).is_err());

    let mut extra = good.clone();
    extra["documents"][0]["records"][0]["extra"] = json!(1);
    assert!(validate_document(&extra, &input_schema).is_err());

    // `body` is required and is an object: the empty body the Python walk skips
    // is dropped before the request is built, so it never means 「declares
    // nothing」 here.
    let mut missing_body = good.clone();
    missing_body["documents"][0]["records"][0]
        .as_object_mut()
        .expect("record")
        .remove("body");
    assert!(
        validate_document(&missing_body, &input_schema).is_err(),
        "body is required"
    );
    let mut null_body = good.clone();
    null_body["documents"][0]["records"][0]["body"] = Value::Null;
    assert!(
        validate_document(&null_body, &input_schema).is_err(),
        "a null body is not an object body"
    );

    let mut empty_id = good.clone();
    empty_id["documents"][0]["queryId"] = json!("");
    assert!(validate_document(&empty_id, &input_schema).is_err());

    let mut bad_title = good.clone();
    bad_title["documents"][0]["identity"]["title"] = json!(0);
    assert!(validate_document(&bad_title, &input_schema).is_err());

    let output_schema = contract("pcb-declarations-v1.schema.json");
    let mut projected = project_document(&good).expect("it projects");
    validate_document(&projected, &output_schema).expect("the positive control");

    let mut net_class = projected.clone();
    net_class["results"][0]["declarations"]["netMeta"][0]["netClass"] = json!("DP1");
    assert!(
        validate_document(&net_class, &output_schema).is_err(),
        "netClass is null in this domain"
    );

    let mut coercion = projected.clone();
    coercion["results"][0]["declarations"]["netMeta"][0]["diffPositive"] = json!("false");
    assert!(
        validate_document(&coercion, &output_schema).is_err(),
        "diffPositive is a boolean or null, never a string"
    );

    let mut string_id = projected.clone();
    string_id["results"][0]["declarations"]["layers"] = json!([]);
    string_id["results"][0]["declarations"]["stackup"] = json!([{"layerId": "1", "zIndex": 2, "material": "", "thickness": 0.0,
                "permittivity": null, "lossTangent": null}]);
    assert!(
        validate_document(&string_id, &output_schema).is_err(),
        "a layer id is an integer"
    );

    projected["results"][0]["declarations"]["netMeta"] = json!([]);
    projected["results"][0]["declarations"]["stackup"] = json!([]);
    validate_document(&projected, &output_schema).expect("three tables, all present");
    projected["results"][0]["declarations"]
        .as_object_mut()
        .expect("declarations")
        .remove("stackup");
    assert!(
        validate_document(&projected, &output_schema).is_err(),
        "a missing table is not 「transferred nothing」"
    );
}
