//! The canonical model, fifth domain: declarations **and** library + design in
//! one answer — 621D6.
//!
//! 621D5 left a `require` build with two processes: `collect_pcb_context` started
//! a `pcb-declarations` batch for the three declaration tables, and
//! `build_design_model` then started a `pcb-design` batch for the library and the
//! DesignModel. Concatenating the two JSON bodies into one domain would not have
//! helped; the second batch would still have been a second process. This domain
//! takes **both** inputs in one document — 621D2's declaration records and
//! 621D4's `designInput` — and answers `declarations + library + design` in one
//! process:
//!
//! ```text
//! document {queryId, identity, declarations, designInput}
//!   → pcb-board (one batch, one process)
//!   → declarations (621D2) + library (621D4) + design (621D4, from that library)
//! ```
//!
//! **Nothing is re-implemented here.** The three tables come from 621D2's own
//! projection ([`crate::model::declarations_of`]), the library and the
//! `DesignModel` from 621D4's one assembly door ([`crate::pcb_design::normalized`],
//! which builds the design from **that** library), and the `queryId`/`identity`/
//! `designInput` checks from 621D4's header
//! ([`crate::pcb_design::document_header`]). A third declaration walk, a second
//! library reading or a design assembled from tables the library did not come
//! from would be the divergence these batches exist to remove.
//!
//! What this module does own is the **transport** of the combined document, and
//! the one shape difference the combination forces: a `pcb-board` document states
//! `declarations` as a fourth sibling of `queryId`/`identity`/`designInput`, so
//! 621D4's header — whose field closure states three — is handed a three-field
//! **view** of the document instead of being taught a field it must not read.
//! The view is a clone of `{queryId, identity, designInput}` built **once** per
//! document in the ceiling pass and taken by that document's answer (so a request
//! is copied once, never once per pass): reading the same bytes through one
//! header is what keeps the identity and design-input contract single-sourced,
//! and it is cheaper than a second copy of D4's validation.
//!
//! The library documents are decoded here (as 621D5 decodes record text) into
//! 621D4's own [`LibraryDoc`]/[`LibRecord`] rows, because D4's record decoder is
//! private to that module; the readings applied to those rows stay D4's.
//!
//! The ceilings are the ones 621D2–D5 already state — [`PCBBOARD_DOCUMENT_LIMIT`]
//! documents, [`PCBBOARD_WORK_ITEM_LIMIT`] work items and
//! [`PCBBOARD_INPUT_LIMIT_BYTES`] bytes — and a work item here is 621D2's record,
//! 621D4's placement, pad and padNet, **and** every `libraryDocuments` record:
//! the two batches' budgets added up, refused before any record's meaning is read.
//! An empty `documents` array is a legal empty answer; a document with an empty
//! `declarations` array is legal too, and still answers its library and design
//! (public `device_metas`/`footprint_titles`/`symbol_pin_names` and a build with
//! no PCB take exactly that path).
//!
//! This module says nothing about **when** the two halves are asked for. The
//! deferred `PcbContext` and the back-fill of the declarations into it are the
//! Python side's half of 621D6 (`boardjson.py`, `epro2_model.py`); a domain that
//! also decided the call order would be a second scheduler.

use serde_json::{Map, Value, json};

use crate::Result;
use crate::model::declarations_of;
use crate::pcb_design::{
    LibRecord, LibraryDoc, PCBDESIGN_DOCUMENT_LIMIT, PCBDESIGN_INPUT_LIMIT_BYTES,
    PCBDESIGN_INPUT_SCHEMA, PCBDESIGN_SCHEMA, PCBDESIGN_WORK_ITEM_LIMIT, document_header,
    normalized,
};

/// Input tag of one canonical-model request; shared with 621D2–D5.
pub const PCBBOARD_INPUT_SCHEMA: &str = PCBDESIGN_INPUT_SCHEMA;

/// Output tag of one canonical-model projection; shared with 621D2–D5.
pub const PCBBOARD_SCHEMA: &str = PCBDESIGN_SCHEMA;

/// The domain this module answers. The root tag is shared, so the `domain`
/// string is what picks the projection.
pub const PCBBOARD_DOMAIN: &str = "pcb-board";

/// 64 MiB, the same byte ceiling 621D2–D5 apply.
pub const PCBBOARD_INPUT_LIMIT_BYTES: usize = PCBDESIGN_INPUT_LIMIT_BYTES;

/// 4096 documents, the same document ceiling 621D2–D5 apply.
pub const PCBBOARD_DOCUMENT_LIMIT: usize = PCBDESIGN_DOCUMENT_LIMIT;

/// 262 144 work items: 621D2's declaration records plus 621D4's placements, pads,
/// padNets and library records, over all documents of the request.
pub const PCBBOARD_WORK_ITEM_LIMIT: usize = PCBDESIGN_WORK_ITEM_LIMIT;

const ROOT_FIELDS: [&str; 3] = ["schema", "domain", "documents"];
/// A `pcb-board` document states 621D2's `declarations` **beside** 621D4's
/// `designInput`; the two are read together because the build needs both.
const DOCUMENT_FIELDS: [&str; 4] = ["queryId", "identity", "declarations", "designInput"];
/// The three fields 621D4's header reads, and the view it is handed.
const HEADER_FIELDS: [&str; 3] = ["queryId", "identity", "designInput"];
const LIBRARY_DOCUMENT_FIELDS: [&str; 3] = ["docType", "uuid", "records"];
const RECORD_FIELDS: [&str; 3] = ["type", "id", "body"];
/// The library document types 621D4 reads. The enum is the contract's; any other
/// value is refused by name.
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

/// A field that is a string or an explicit `null`: a library document's `uuid`
/// and a record's `id` both state 「none」 that way, never as `""` invented here.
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

/// A `string|null` field as the value it states: an explicit `null` is `None`,
/// an empty string is kept as stated (DEVICE/FOOTPRINT accept it, and SYMBOL's
/// `if not uuid` rejects it later where Python rejects it).
fn optional_string(object: &Map<String, Value>, key: &str, where_: &str) -> Result<Option<String>> {
    match required(object, key, where_)? {
        Value::String(text) => Ok(Some(text.clone())),
        _ => Ok(None),
    }
}

// ---------------------------------------------------------------- the library

/// One `libraryDocuments` entry's header — the type and the uuid — checked in the
/// ceiling pass and again in the decode pass, so the rule lives in one place.
fn library_document_header(
    fields: &Map<String, Value>,
    spot: &str,
) -> Result<(String, Option<String>)> {
    only_fields(fields, &LIBRARY_DOCUMENT_FIELDS, spot)?;
    let doc_type = string_field(fields, "docType", spot)?;
    if !DOC_TYPES.contains(&doc_type.as_str()) {
        return Err(shape(format!(
            "{spot}.docType is {doc_type:?}; this domain reads {} only",
            DOC_TYPES.join("/")
        )));
    }
    string_or_null_field(fields, "uuid", spot)?;
    let uuid = optional_string(fields, "uuid", spot)?;
    Ok((doc_type, uuid))
}

/// How many records one `libraryDocuments` array states, without reading one of
/// them: every row counts toward the work-item ceiling, whatever its type.
fn library_record_count(rows: &[Value], where_: &str) -> Result<usize> {
    let mut count = 0;
    for (index, entry) in rows.iter().enumerate() {
        let spot = format!("{where_}[{index}]");
        let fields = object(entry, &spot)?;
        library_document_header(fields, &spot)?;
        count += array(
            required(fields, "records", &spot)?,
            &format!("{spot}.records"),
        )?
        .len();
    }
    Ok(count)
}

/// Decode one `libraryDocuments` array into 621D4's own rows.
///
/// This is the transport decode D4 keeps private to its module; the readings
/// applied to the rows (last META, the two-phase pin walk, the design assembled
/// from them) are D4's [`normalized`], not a copy of it.
fn library_documents(rows: &[Value], where_: &str) -> Result<Vec<LibraryDoc>> {
    let mut documents = Vec::with_capacity(rows.len());
    for (index, entry) in rows.iter().enumerate() {
        let spot = format!("{where_}[{index}]");
        let fields = object(entry, &spot)?;
        let (doc_type, uuid) = library_document_header(fields, &spot)?;
        let records_spot = format!("{spot}.records");
        let record_rows = array(required(fields, "records", &spot)?, &records_spot)?;
        let mut records = Vec::with_capacity(record_rows.len());
        for (record_index, record) in record_rows.iter().enumerate() {
            let record_spot = format!("{records_spot}[{record_index}]");
            let record_fields = object(record, &record_spot)?;
            only_fields(record_fields, &RECORD_FIELDS, &record_spot)?;
            let kind = string_field(record_fields, "type", &record_spot)?;
            string_or_null_field(record_fields, "id", &record_spot)?;
            let id = optional_string(record_fields, "id", &record_spot)?;
            let body = object(
                required(record_fields, "body", &record_spot)?,
                &format!("{record_spot}.body"),
            )?
            .clone();
            records.push(LibRecord {
                kind,
                id,
                body,
                where_: record_spot,
            });
        }
        documents.push(LibraryDoc {
            doc_type,
            uuid,
            records,
        });
    }
    Ok(documents)
}

// ---------------------------------------------------------------- documents

/// One document's request: 621D2's records beside 621D4's design input.
struct BoardDocument<'a> {
    /// `{queryId, identity, designInput}` — the object 621D4's header validates.
    /// The document's fourth field, `declarations`, is not part of it: D4 reads
    /// three fields, and it is not taught a fourth it must never look at.
    view: Value,
    /// The document's declaration records, borrowed from the request.
    declarations: &'a Vec<Value>,
    /// `documents[i]`, for the refusals this module raises itself.
    where_: String,
}

/// One document's request plus its work items — the ceilings are counted over
/// every document before any record's meaning is read.
fn board_document<'a>(
    value: &'a Value,
    index: usize,
    seen: &mut Vec<String>,
) -> Result<(BoardDocument<'a>, usize)> {
    let where_ = format!("documents[{index}]");
    let fields = object(value, &where_)?;
    only_fields(fields, &DOCUMENT_FIELDS, &where_)?;
    let declarations = array(
        required(fields, "declarations", &where_)?,
        &format!("{where_}.declarations"),
    )?;

    let mut view = Map::new();
    for key in HEADER_FIELDS {
        // Compared by name rather than by reference: the header's own closure
        // states these three, so the view carries exactly them.
        view.insert(key.to_owned(), required(fields, key, &where_)?.clone());
    }
    let view = Value::Object(view);
    let header = document_header(&view, index, seen)?;
    let library_spot = format!("{}.libraryDocuments", header.where_);
    let library_rows = array(
        required(header.design_input, "libraryDocuments", &header.where_)?,
        &library_spot,
    )?;
    let items = declarations.len()
        + header.placements.len()
        + header.pads.len()
        + header.pad_nets.len()
        + library_record_count(library_rows, &library_spot)?;
    Ok((
        BoardDocument {
            view,
            declarations,
            where_,
        },
        items,
    ))
}

/// Project one **already parsed** canonical-model request of this domain.
pub fn project_document(payload: &Value) -> Result<Value> {
    let root = object(payload, "a canonical-model input")?;
    only_fields(root, &ROOT_FIELDS, "a canonical-model input")?;
    match required(root, "schema", "a canonical-model input")? {
        Value::String(tag) if tag == PCBBOARD_INPUT_SCHEMA => {}
        other => {
            return Err(shape(format!(
                "unsupported canonical-model input schema: {}",
                canonical_hint(other)
            )));
        }
    }
    match required(root, "domain", "a canonical-model input")? {
        Value::String(tag) if tag == PCBBOARD_DOMAIN => {}
        Value::String(tag) => {
            return Err(shape(format!(
                "domain {tag:?} is not projected by this version; this version projects \
                 {PCBBOARD_DOMAIN:?} here, and a new domain needs its own versioned fields"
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
    // Both ceilings before any record's meaning is read: a request that may not
    // be answered in full is not partially answered.
    if documents.len() > PCBBOARD_DOCUMENT_LIMIT {
        return Err(shape(format!(
            "a canonical-model request states {} documents, over the {PCBBOARD_DOCUMENT_LIMIT} \
             document limit",
            documents.len()
        )));
    }
    let mut seen: Vec<String> = Vec::with_capacity(documents.len());
    let mut requests = Vec::with_capacity(documents.len());
    let mut items: u128 = 0;
    for (index, document) in documents.iter().enumerate() {
        let (request, count) = board_document(document, index, &mut seen)?;
        items += count as u128;
        requests.push(request);
    }
    if items > PCBBOARD_WORK_ITEM_LIMIT as u128 {
        return Err(shape(format!(
            "a canonical-model request states {items} work items, over the \
             {PCBBOARD_WORK_ITEM_LIMIT} work item limit"
        )));
    }

    let mut answered: Vec<String> = Vec::with_capacity(requests.len());
    let mut results: Vec<Value> = Vec::with_capacity(requests.len());
    // Taken by value: each document's view is consumed by its own answer and then
    // dropped, so the copy this module made is never held beside the whole answer.
    for (index, request) in requests.into_iter().enumerate() {
        // Re-derived for the answer: the header borrows the document it reads,
        // and the ceiling pass could not keep those borrows. The batch-level
        // uniqueness it also checks was already enforced there, and `answered`
        // enforces it again on the same values.
        let header = document_header(&request.view, index, &mut answered)?;
        // 621D2's three tables, through 621D2's own projection.
        let declarations = declarations_of(
            request.declarations,
            &format!("{}.declarations", request.where_),
        )?;
        let library_spot = format!("{}.libraryDocuments", header.where_);
        let library_rows = array(
            required(header.design_input, "libraryDocuments", &header.where_)?,
            &library_spot,
        )?;
        // 621D4's library and the design assembled from **that** library.
        let (library, design) = normalized(
            header.project,
            header.placements,
            header.pads,
            header.pad_nets,
            &library_documents(library_rows, &library_spot)?,
            &header.where_,
        )?;
        results.push(json!({
            "queryId": header.query_id,
            // Echoed verbatim: a model that re-derived an identity could state a
            // host the request never mentioned.
            "identity": header.identity,
            "declarations": declarations,
            "library": library,
            "design": design,
        }));
    }
    Ok(json!({
        "schema": PCBBOARD_SCHEMA,
        "domain": PCBBOARD_DOMAIN,
        "results": results,
    }))
}

/// Project one **stdin body** of this domain.
///
/// `model::project_json` already applies the byte ceiling before it dispatches on
/// the domain; this entry point restates it for a caller that holds the bytes
/// itself, and refuses a non-finite number the same way the other domains do.
pub fn project_json(input: &[u8]) -> Result<Value> {
    if input.len() > PCBBOARD_INPUT_LIMIT_BYTES {
        return Err(shape(format!(
            "canonical-model input is {} bytes, over the {PCBBOARD_INPUT_LIMIT_BYTES} byte limit",
            input.len()
        )));
    }
    let payload: Value = serde_json::from_slice(input)?;
    crate::schema::ensure_finite(&payload)?;
    project_document(&payload)
}
