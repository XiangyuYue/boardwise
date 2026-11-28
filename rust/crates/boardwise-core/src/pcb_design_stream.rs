//! The canonical model, fourth domain: surviving EPRU record text — 621D5.
//!
//! 621D4's canonical record JSON is semantically correct, but a `require` build
//! paid for it on the Python side: every record became a `{type, id, body}`
//! object, was JSON-encoded, and was decoded again here. 621D5 sends the
//! **surviving record lines themselves** — the lines the Python consistent
//! `Document` kept — and this module frames them with the EPRU line reader that
//! already exists ([`crate::epru::iter_epru_records`]), then hands the rows to
//! 621D4's one assembly entry ([`crate::pcb_design::normalized`]).
//!
//! ```text
//! Python consistent Document.records + its raw text block
//!   → every surviving record line of one library document (bodies not reserialised)
//!   → pcb-design-stream (one batch per PCB document)
//!   → the same library + DesignModel D4 states
//! ```
//!
//! **Consistency is not adjudicated a second time here.** Every `docType`/`uuid`/
//! `text` triple comes from the same consistent `Document`, and `text` is meant to
//! carry only the lines of records whose body survived. This side compares no
//! ticket or client and chooses no version: it decodes the lines it was given, in
//! the order it was given them, and lets the 621D4 readings (last META, last
//! document, the two-phase pin walk) speak.
//!
//! That is a division of labour, **not** a proof: this domain cannot tell which
//! line the consistent view eliminated, and it must not pretend otherwise. A line
//! a caller added cannot be told apart from a line that survived — an extra later
//! `META` wins the last-META reading just as a real one would — so the correctness
//! of the surviving set rests on the Python consistent slice and on the
//! differential that compares this domain's answer against 621D4's, never on this
//! module. What this side does do is refuse the lines that a correct slice cannot
//! contain (`DOCHEAD`, an empty body) rather than fold them into the readings.
//!
//! What is refused is **damage**, by name, with no repair and no partial answer:
//!
//! * a line the EPRU framing cannot decode (`malformed` — no `||`, torn
//!   envelope, unreadable JSON), which means the caller sliced its text wrong;
//! * a `DOCHEAD` line — a fragment states the surviving records of **one** library
//!   document and never its own head, so a head here is a slice that took a
//!   document boundary along, and reading it as one more record would let a
//!   document frame reach a library walk;
//! * an empty-body line (`{envelope}||`, the V4 EOF shape) — the surviving set
//!   excludes every `body is None` record, so such a line was not surviving, and
//!   this side neither drops it silently nor repairs it into an empty object;
//! * a body that decodes to something other than an object (Python's `body=None`
//!   for a non-object body, which the consistent view also excludes);
//! * an envelope `id` that is neither a string nor `null` — 621D4's record `id`
//!   is `string|null`, and a library key is never spelled from a bool or a map.
//!
//! The two line shapes that are **legal** input are the ones the framing already
//! recognises: a record terminated by `|` (V3) and a final record that states its
//! body without the terminator (the V4 EOF variant of a bodyful line). Neither is
//! used to add, delete or repair a record.
//!
//! The ceilings are 621D4's, refused before any record's meaning is read:
//! [`PCBDESIGN_DOCUMENT_LIMIT`] documents, [`PCBDESIGN_WORK_ITEM_LIMIT`] work
//! items — placements + pads + padNets + every non-blank fragment line, which is
//! exactly the predicate the line reader applies — and
//! [`PCBDESIGN_INPUT_LIMIT_BYTES`] bytes (64 MiB). An empty `documents` array is
//! a legal empty answer; an empty `text` is a legal fragment that keeps its
//! document and contributes no library row.

use serde_json::{Map, Value, json};

use crate::Result;
use crate::pcb_design::{
    LibRecord, LibraryDoc, PCBDESIGN_DOCUMENT_LIMIT, PCBDESIGN_INPUT_LIMIT_BYTES,
    PCBDESIGN_INPUT_SCHEMA, PCBDESIGN_SCHEMA, PCBDESIGN_WORK_ITEM_LIMIT, document_header,
    normalized,
};

/// The domain this module answers. The root input tag and the output tag are
/// shared with 621D2–D4; the `domain` string is what picks the projection, and
/// this one is what says 「these records arrived as text」.
pub const PCBDESIGNSTREAM_DOMAIN: &str = "pcb-design-stream";

const ROOT_FIELDS: [&str; 3] = ["schema", "domain", "documents"];
/// A library document states its **text** where 621D4 states `records`.
const LIBRARY_DOCUMENT_FIELDS: [&str; 3] = ["docType", "uuid", "text"];
const DOC_TYPES: [&str; 3] = ["DEVICE", "FOOTPRINT", "SYMBOL"];

fn shape(message: impl Into<String>) -> crate::ContractError {
    crate::ContractError::Shape(message.into())
}

fn type_name(value: &Value) -> &'static str {
    match value {
        Value::Null => "null",
        Value::Bool(_) => "boolean",
        Value::Number(_) => "number",
        Value::String(_) => "string",
        Value::Array(_) => "array",
        Value::Object(_) => "object",
    }
}

/// A short, quote-free rendering of an offending value for an error message.
fn canonical_hint(value: &Value) -> String {
    let text = serde_json::to_string(value).unwrap_or_else(|_| "?".to_owned());
    if text.chars().count() > 32 {
        let mut cut: String = text.chars().take(32).collect();
        cut.push('…');
        cut
    } else {
        text
    }
}

fn object<'a>(value: &'a Value, where_: &str) -> Result<&'a Map<String, Value>> {
    value.as_object().ok_or_else(|| {
        shape(format!(
            "{where_} is a JSON object, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))
    })
}

fn array<'a>(value: &'a Value, where_: &str) -> Result<&'a Vec<Value>> {
    value.as_array().ok_or_else(|| {
        shape(format!(
            "{where_} is a JSON array, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))
    })
}

fn only_fields(object: &Map<String, Value>, allowed: &[&str], where_: &str) -> Result<()> {
    for key in object.keys() {
        if !allowed.contains(&key.as_str()) {
            return Err(shape(format!(
                "{where_} states {} only, got an extra {key:?}",
                allowed.join("/")
            )));
        }
    }
    Ok(())
}

fn required<'a>(object: &'a Map<String, Value>, key: &str, where_: &str) -> Result<&'a Value> {
    object
        .get(key)
        .ok_or_else(|| shape(format!("{where_} is missing the required field {key:?}")))
}

fn string_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<String> {
    let value = required(object, key, where_)?;
    value.as_str().map(str::to_owned).ok_or_else(|| {
        shape(format!(
            "{where_}.{key} must be a JSON string, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))
    })
}

/// A field that is a string or an explicit `null`. An empty string is kept as
/// stated (DEVICE/FOOTPRINT keys accept it; SYMBOL rejects it later, where
/// Python's `if not uuid` does).
fn string_or_null_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<()> {
    match required(object, key, where_)? {
        Value::String(_) | Value::Null => Ok(()),
        other => Err(shape(format!(
            "{where_}.{key} must be a JSON string or null, got {} ({})",
            canonical_hint(other),
            type_name(other)
        ))),
    }
}

// --------------------------------------------------------------- the fragments

/// One `{envelope}||{body}|` fragment line as this domain files it.
///
/// Only the three fields 621D4's record states are kept: the type as the
/// envelope spells it, the id as a string (or nothing), and the decoded body
/// object. The line number stays in `where_` so a refusal names the line.
fn fragment_records(text: &str, where_: &str) -> Result<Vec<LibRecord>> {
    let mut records = Vec::new();
    for record in crate::epru::iter_epru_records(text) {
        let line_spot = format!("{where_}[{}]", record.line_no);
        if record.malformed {
            return Err(shape(format!(
                "{line_spot} is not an EPRU record line (`{{envelope}}||{{body}}|`); a \
                 fragment carries surviving record text only, and a line this side cannot \
                 frame is a caller that sliced its text wrong"
            )));
        }
        if record.record_type == crate::epru::DOCHEAD_RECORD_TYPE {
            return Err(shape(format!(
                "{line_spot} is a DOCHEAD record; a fragment states the surviving records of \
                 one library document and never its own head, so a head here is a slice that \
                 took a document boundary along — it is neither read as one more record nor \
                 used to choose a version"
            )));
        }
        if record.empty_body {
            return Err(shape(format!(
                "{line_spot} states an empty body (`{{envelope}}||`); the consistent view a \
                 fragment is sliced from excludes every body=None record, so this line was \
                 not surviving — it is neither dropped silently nor repaired into an empty \
                 object"
            )));
        }
        let Some(body) = record.body else {
            // Decoded, but not an object: Python's `body is None` for a
            // non-object body, which the surviving set excludes as well.
            return Err(shape(format!(
                "{line_spot} states a body that is not a JSON object; a surviving record \
                 carries an object body (a non-object body is Python's body=None)"
            )));
        };
        let id = match record.envelope_id {
            // 621D4's record id is `string|null`: an absent id is the null.
            None | Some(Value::Null) => None,
            Some(Value::String(text)) => Some(text),
            Some(other) => {
                return Err(shape(format!(
                    "{line_spot} states an envelope id that is not a JSON string or null, \
                     got {} ({})",
                    canonical_hint(&other),
                    type_name(&other)
                )));
            }
        };
        records.push(LibRecord {
            kind: record.record_type,
            id,
            body,
            where_: line_spot,
        });
    }
    Ok(records)
}

/// One DEVICE/FOOTPRINT/SYMBOL document **before** its text is decoded: the
/// ceilings are counted over these rows, and only then is a line read.
struct FragmentDoc {
    doc_type: String,
    uuid: Option<String>,
    text: String,
    where_: String,
}

/// How many records a fragment states, without decoding one of them: every
/// non-blank line is a record, which is the predicate
/// [`crate::epru::iter_epru_records`] applies.
fn fragment_work_items(text: &str) -> usize {
    text.split('\n').filter(|line| !line.is_empty()).count()
}

fn fragments(rows: &[Value], where_: &str) -> Result<Vec<FragmentDoc>> {
    let mut documents = Vec::with_capacity(rows.len());
    for (index, entry) in rows.iter().enumerate() {
        let spot = format!("{where_}.libraryDocuments[{index}]");
        let fields = object(entry, &spot)?;
        only_fields(fields, &LIBRARY_DOCUMENT_FIELDS, &spot)?;
        let doc_type = string_field(fields, "docType", &spot)?;
        if !DOC_TYPES.contains(&doc_type.as_str()) {
            return Err(shape(format!(
                "{spot}.docType is {doc_type:?}; this domain reads {} only",
                DOC_TYPES.join("/")
            )));
        }
        string_or_null_field(fields, "uuid", &spot)?;
        let uuid = match required(fields, "uuid", &spot)? {
            Value::String(text) => Some(text.clone()),
            _ => None,
        };
        let text = string_field(fields, "text", &spot)?;
        documents.push(FragmentDoc {
            doc_type,
            uuid,
            text,
            where_: format!("{spot}.text"),
        });
    }
    Ok(documents)
}

/// The surviving records of every fragment, decoded only once both ceilings
/// have passed.
fn decoded(documents: Vec<FragmentDoc>) -> Result<Vec<LibraryDoc>> {
    let mut library = Vec::with_capacity(documents.len());
    for document in documents {
        let records = fragment_records(&document.text, &document.where_)?;
        library.push(LibraryDoc {
            doc_type: document.doc_type,
            uuid: document.uuid,
            records,
        });
    }
    Ok(library)
}

// ---------------------------------------------------------------- documents

/// One document's request: the header 621D2–D4 state identically, plus this
/// domain's fragments. Everything is borrowed from the request.
struct StreamDocument<'a> {
    query_id: String,
    identity: &'a Value,
    project: &'a Value,
    placements: &'a [Value],
    pads: &'a [Value],
    pad_nets: &'a [Value],
    fragments: Vec<FragmentDoc>,
    where_: String,
}

fn request_documents<'a>(
    documents: &'a [Value],
    seen: &mut Vec<String>,
) -> Result<(Vec<StreamDocument<'a>>, u128)> {
    let mut requests = Vec::with_capacity(documents.len());
    let mut items: u128 = 0;
    for (index, document) in documents.iter().enumerate() {
        let header = document_header(document, index, seen)?;
        let where_ = header.where_.clone();
        let library_spot = format!("{where_}.libraryDocuments");
        let rows = array(
            required(header.design_input, "libraryDocuments", &where_)?,
            &library_spot,
        )?;
        let fragments = fragments(rows, &where_)?;
        items += (header.placements.len()
            + header.pads.len()
            + header.pad_nets.len()
            + fragments
                .iter()
                .map(|document| fragment_work_items(&document.text))
                .sum::<usize>()) as u128;
        requests.push(StreamDocument {
            query_id: header.query_id,
            identity: header.identity,
            project: header.project,
            placements: header.placements,
            pads: header.pads,
            pad_nets: header.pad_nets,
            fragments,
            where_,
        });
    }
    Ok((requests, items))
}

/// Project one **already parsed** canonical-model request of this domain.
pub fn project_document(payload: &Value) -> Result<Value> {
    let root = object(payload, "a canonical-model input")?;
    only_fields(root, &ROOT_FIELDS, "a canonical-model input")?;
    match required(root, "schema", "a canonical-model input")? {
        Value::String(tag) if tag == PCBDESIGN_INPUT_SCHEMA => {}
        other => {
            return Err(shape(format!(
                "unsupported canonical-model input schema: {}",
                canonical_hint(other)
            )));
        }
    }
    match required(root, "domain", "a canonical-model input")? {
        Value::String(tag) if tag == PCBDESIGNSTREAM_DOMAIN => {}
        Value::String(tag) => {
            return Err(shape(format!(
                "domain {tag:?} is not projected by this version; this version projects \
                 {PCBDESIGNSTREAM_DOMAIN:?} here, and a new domain needs its own versioned fields"
            )));
        }
        other => {
            return Err(shape(format!(
                "a canonical-model input states a domain string, got {} ({})",
                canonical_hint(other),
                type_name(other)
            )));
        }
    }
    let documents = array(
        required(root, "documents", "a canonical-model input")?,
        "documents",
    )?;
    // Both ceilings before any record is read: a request that may not be
    // answered in full is not partially answered.
    if documents.len() > PCBDESIGN_DOCUMENT_LIMIT {
        return Err(shape(format!(
            "a canonical-model request states {} documents, over the {PCBDESIGN_DOCUMENT_LIMIT} \
             document limit",
            documents.len()
        )));
    }
    let mut seen: Vec<String> = Vec::with_capacity(documents.len());
    let (requests, items) = request_documents(documents, &mut seen)?;
    if items > PCBDESIGN_WORK_ITEM_LIMIT as u128 {
        return Err(shape(format!(
            "a canonical-model request states {items} work items, over the \
             {PCBDESIGN_WORK_ITEM_LIMIT} work item limit"
        )));
    }

    let mut results: Vec<Value> = Vec::with_capacity(requests.len());
    for request in requests {
        // One door, shared with 621D4: the library readings and the design
        // assembled from them are the production ones, not a second copy.
        let (library, design) = normalized(
            request.project,
            request.placements,
            request.pads,
            request.pad_nets,
            &decoded(request.fragments)?,
            &request.where_,
        )?;
        results.push(json!({
            "queryId": request.query_id,
            // Echoed verbatim: a model that re-derived an identity could state a
            // host the request never mentioned.
            "identity": request.identity,
            "library": library,
            "design": design,
        }));
    }
    Ok(json!({
        "schema": PCBDESIGN_SCHEMA,
        "domain": PCBDESIGNSTREAM_DOMAIN,
        "results": results,
    }))
}

/// Project one **stdin body** of this domain.
///
/// `model::project_json` already applies the byte ceiling before it dispatches
/// on the domain; this entry point restates it for a caller that holds the bytes
/// itself, and refuses a non-finite number the same way the other domains do.
pub fn project_json(input: &[u8]) -> Result<Value> {
    if input.len() > PCBDESIGN_INPUT_LIMIT_BYTES {
        return Err(shape(format!(
            "canonical-model input is {} bytes, over the {PCBDESIGN_INPUT_LIMIT_BYTES} byte limit",
            input.len()
        )));
    }
    let payload: Value = serde_json::from_slice(input)?;
    crate::schema::ensure_finite(&payload)?;
    project_document(&payload)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn request(text: &str) -> Value {
        json!({
            "schema": PCBDESIGN_INPUT_SCHEMA,
            "domain": PCBDESIGNSTREAM_DOMAIN,
            "documents": [{
                "queryId": "pcb0",
                "identity": {
                    "source": "synthetic", "boardUuid": "", "title": null,
                    "editVersion": "4.1.94",
                },
                "designInput": {
                    "project": {"title": "synthetic"},
                    "placements": [], "pads": [], "padNets": [],
                    "libraryDocuments": [
                        {"docType": "DEVICE", "uuid": "dev1", "text": text},
                    ],
                },
            }],
        })
    }

    #[test]
    fn a_fragment_that_states_no_record_still_keeps_its_document() {
        let projected = project_document(&request("")).expect("an empty fragment projects");
        assert_eq!(projected["results"][0]["library"]["devices"], json!({}));
        assert_eq!(projected["results"][0]["design"]["components"], json!([]));
    }

    #[test]
    fn a_superseded_meta_is_read_as_written_because_last_wins_speaks() {
        let text = concat!(
            r#"{"type":"META","id":"META"}||{"title":"1k"}|"#,
            "\n",
            r#"{"type":"META","id":"META"}||{"title":"10k"}|"#,
        );
        let projected = project_document(&request(text)).expect("both lines project");
        assert_eq!(
            projected["results"][0]["library"]["devices"]["dev1"]["title"],
            "10k"
        );
    }

    #[test]
    fn a_fragment_line_that_is_not_a_record_line_is_refused_by_line() {
        let message = format!(
            "{}",
            project_document(&request("not a record line")).expect_err("this line is not framed")
        );
        assert!(
            message.contains("documents[0].designInput.libraryDocuments[0].text[0]"),
            "{message}"
        );
        assert!(message.contains("EPRU"), "{message}");
    }

    #[test]
    fn a_v4_eof_empty_body_line_is_refused_by_name() {
        let message = format!(
            "{}",
            project_document(&request("{\"type\":\"META\",\"id\":\"META\"}||"))
                .expect_err("an empty body is not a surviving record")
        );
        assert!(message.contains("empty body"), "{message}");
    }
}
