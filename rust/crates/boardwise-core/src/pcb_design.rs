//! The canonical model, third domain: raw PCB library documents and the
//! `DesignModel` they feed — 621D4.
//!
//! 621D3 still left three library tables on the Python side (`device_metas`,
//! `footprint_titles`, `symbol_pin_names`), so a `require` build would have
//! needed three processes: declarations, library, connectivity. This domain
//! takes the **raw** DEVICE/FOOTPRINT/SYMBOL documents together with the
//! `PcbContext` tables in one request and answers both halves in one process:
//! the canonical `library` and the full `design`. The `design` is assembled
//! through [`crate::connectivity`] from **this** library, never from a second
//! copy of the tables, because a public library API and the model disagreeing
//! about a part is worse than no model.
//!
//! The library readings are the PCB ones, and they are not 038L/M/N's
//! first-wins differential projection (`tasks/621d4_pcb_design_library.md` §3):
//!
//! * **DEVICE** — every `META` of every DEVICE document, **last META / last
//!   document wins**, exactly like a Python dict assignment. `title` is
//!   `str(body.get("title") or "")` and is **not** trimmed, so `"null"` survives
//!   and an empty title still occupies its uuid. `attributes` is
//!   `optional_object`: absent or `null` → `{}`, an object passes through, and
//!   anything else (a list, a number, a string) is refused by name.
//! * **FOOTPRINT** — the same walk onto `uuid → title`; an empty title does not
//!   block a later META, because the reading is last-wins by construction.
//! * **SYMBOL** — `if not uuid` skips the whole document (the empty string is
//!   falsy in Python; DEVICE/FOOTPRINT only reject `None`). Two phases, because
//!   a 3.2.186 incremental save appends a changed pin's ATTR records to the end
//!   of the document: first every `PIN` becomes an empty `[number, name]` pair
//!   indexed under **both** spellings (`str(record.id)` when truthy and
//!   `e<zIndex>`), then the records are walked again — a `PIN` opens its slot by
//!   its own id first and the `e<zIndex>` key second, an `ATTR` reads only
//!   `Pin Number`/`Pin Name` and lands on the slot its `parentId` names, or on
//!   the open slot when it names nothing this walk indexed. Each field is
//!   **first-writer-wins**, and a `parentId` that hit a slot whose field is
//!   already written does **not** fall back to the open slot. `Pin Type` and
//!   every other ATTR are not read. The table keeps `{number: name}` for pairs
//!   where both are non-empty; a repeated number takes the last name, an empty
//!   table is skipped so it cannot clear an earlier one, and a later non-empty
//!   table for one uuid replaces the earlier one.
//!
//! Scalar `str()` spellings are reproduced (`True`/`False`/`None`, integers as
//! written, floats as `repr`); a **container** value's `repr()` is not
//! reproduced here, so it is refused by name instead of being spelled in a
//! dialect this side would have to keep in step with CPython (§3, last
//! paragraph).
//!
//! The shape is closed, and one bad document refuses the whole batch: no
//! truncation, no partial answer, no fallback. Ceilings are refused before any
//! record is read — [`PCBDESIGN_DOCUMENT_LIMIT`] documents,
//! [`PCBDESIGN_WORK_ITEM_LIMIT`] work items (placements + pads + padNets + every
//! libraryDocument record) and [`PCBDESIGN_INPUT_LIMIT_BYTES`] bytes (64 MiB).
//! An empty `documents` array is a legal empty answer; a document whose tables
//! and library documents are all empty still answers its library and design.

use std::collections::HashMap;

use serde_json::{Map, Value, json};

use crate::{ContractError, Result};

/// Input tag of one canonical-model request; shared with the other domains.
pub const PCBDESIGN_INPUT_SCHEMA: &str = "boardwise.canonical-model-input/1";

/// Output tag of one canonical-model projection.
pub const PCBDESIGN_SCHEMA: &str = "boardwise.canonical-model/1";

/// The domain this module answers. The root tag is shared, so the `domain`
/// string is what picks the projection.
pub const PCBDESIGN_DOMAIN: &str = "pcb-design";

/// The largest body this surface will read: 64 MiB, the same ceiling the model
/// surface applies before it dispatches on the domain.
pub const PCBDESIGN_INPUT_LIMIT_BYTES: usize = 64 * 1024 * 1024;

/// The most documents one request may carry: 4096.
pub const PCBDESIGN_DOCUMENT_LIMIT: usize = 4096;

/// The most work items one request may carry, over all its documents: 262 144.
pub const PCBDESIGN_WORK_ITEM_LIMIT: usize = 262_144;

const ROOT_FIELDS: [&str; 3] = ["schema", "domain", "documents"];
const DOCUMENT_FIELDS: [&str; 3] = ["queryId", "identity", "designInput"];
const IDENTITY_FIELDS: [&str; 4] = ["source", "boardUuid", "title", "editVersion"];
const DESIGN_INPUT_FIELDS: [&str; 5] = [
    "project",
    "placements",
    "pads",
    "padNets",
    "libraryDocuments",
];
const LIBRARY_DOCUMENT_FIELDS: [&str; 3] = ["docType", "uuid", "records"];
const RECORD_FIELDS: [&str; 3] = ["type", "id", "body"];
const DOC_TYPES: [&str; 3] = ["DEVICE", "FOOTPRINT", "SYMBOL"];

/// The two ATTR keys `symbol_pin_names` reads; `Pin Type` is deliberately not
/// among them.
const PIN_NUMBER_KEY: &str = "Pin Number";
const PIN_NAME_KEY: &str = "Pin Name";

fn shape(message: impl Into<String>) -> ContractError {
    ContractError::Shape(message.into())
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

fn object_field<'a>(
    fields: &'a Map<String, Value>,
    key: &str,
    where_: &str,
) -> Result<&'a Map<String, Value>> {
    object(required(fields, key, where_)?, &format!("{where_}.{key}"))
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

fn query_id(object: &Map<String, Value>, where_: &str) -> Result<String> {
    let value = required(object, "queryId", where_)?;
    value
        .as_str()
        .filter(|text| !text.is_empty())
        .map(str::to_owned)
        .ok_or_else(|| {
            shape(format!(
                "{where_} states a non-empty queryId, got {} ({})",
                canonical_hint(value),
                type_name(value)
            ))
        })
}

// ------------------------------------------------------- the Python readings

/// Python's `str(value)` for the scalars a library body may hold.
///
/// A container has a `repr()` spelling too (`"['a']"`), but reproducing CPython's
/// container `repr` is not part of this slice and guessing at it would be a
/// silent divergence in a library name: it is refused by name instead.
fn python_str(value: &Value, where_: &str) -> Result<String> {
    match value {
        Value::String(text) => Ok(text.clone()),
        Value::Bool(true) => Ok("True".to_owned()),
        Value::Bool(false) => Ok("False".to_owned()),
        // `str(2)` is `2` and `str(2.0)` is `2.0`: an integer literal keeps its
        // own digits, a float goes through `float.__repr__`.
        Value::Number(number) if number.is_f64() => Ok(crate::python_float_repr(
            crate::number_as_f64(number).unwrap_or(f64::NAN),
        )),
        Value::Number(number) => Ok(number.to_string()),
        Value::Null => Ok("None".to_owned()),
        Value::Array(_) | Value::Object(_) => Err(shape(format!(
            "{where_} is {} ({}), whose Python repr is not reproduced by this \
             domain; a library name is a scalar",
            canonical_hint(value),
            type_name(value)
        ))),
    }
}

/// `str(body.get(key) or "")` — a falsy value (absent, `null`, `false`, `0`,
/// `""`, an empty list or object) reads as the empty string. Used for a title,
/// an ATTR `key` and a `parentId`, all of which Python reads this way.
fn str_or_empty(body: &Map<String, Value>, key: &str, where_: &str) -> Result<String> {
    match body.get(key) {
        None => Ok(String::new()),
        Some(value) if !crate::python_truthy(value) => Ok(String::new()),
        Some(value) => python_str(value, &format!("{where_}.{key}")),
    }
}

/// `f"e{body.get('zIndex')}"`: the key as Python spells the scalar, with an
/// absent key reading as `str(None)` — `eNone` — exactly like the f-string.
fn e_key(body: &Map<String, Value>, where_: &str) -> Result<String> {
    let text = match body.get("zIndex") {
        None => "None".to_owned(),
        Some(value) => python_str(value, &format!("{where_}.zIndex"))?,
    };
    Ok(format!("e{text}"))
}

/// `str(body.get("value") or "").strip()` with the two skips the pin walk has:
/// empty and the lowercase `"null"` literal.
fn pin_attr_value(body: &Map<String, Value>, where_: &str) -> Result<Option<String>> {
    let text = str_or_empty(body, "value", where_)?;
    let stripped = text.trim_matches(crate::python_whitespace);
    if stripped.is_empty() || stripped == "null" {
        return Ok(None);
    }
    Ok(Some(stripped.to_owned()))
}

/// `optional_object(body.get(key), where)`: `None` (absent or explicit `null`)
/// is `{}`, an object passes through, and everything else is a structure error —
/// a list or a number here is a damaged library file, not an empty attribute map.
fn optional_object(
    body: &Map<String, Value>,
    key: &str,
    where_: &str,
) -> Result<Map<String, Value>> {
    match body.get(key) {
        None | Some(Value::Null) => Ok(Map::new()),
        Some(Value::Object(fields)) => Ok(fields.clone()),
        Some(other) => Err(shape(format!(
            "{where_}.{key} is {} ({}); a library attributes block is an object \
             or null (optional_object), and anything else is a damaged file",
            canonical_hint(other),
            type_name(other)
        ))),
    }
}

// ------------------------------------------------------------- the requests

/// One library record, parsed once: the semantics walk needs both passes over
/// the same rows, and the `where_` is what names the offending record.
///
/// `pub(crate)` because 621D5's stream domain builds these rows from EPRU record
/// text instead of canonical records: the two transports must land on **this**
/// type, so the library readings below stay one implementation.
pub(crate) struct LibRecord {
    pub(crate) kind: String,
    pub(crate) id: Option<String>,
    pub(crate) body: Map<String, Value>,
    pub(crate) where_: String,
}

/// One DEVICE/FOOTPRINT/SYMBOL document as the request states it.
pub(crate) struct LibraryDoc {
    pub(crate) doc_type: String,
    pub(crate) uuid: Option<String>,
    pub(crate) records: Vec<LibRecord>,
}

fn library_documents(value: &[Value], where_: &str) -> Result<Vec<LibraryDoc>> {
    let mut documents = Vec::with_capacity(value.len());
    for (index, entry) in value.iter().enumerate() {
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
        let records_spot = format!("{spot}.records");
        let records = array(required(fields, "records", &spot)?, &records_spot)?;
        let mut parsed = Vec::with_capacity(records.len());
        for (record_index, record) in records.iter().enumerate() {
            let record_spot = format!("{records_spot}[{record_index}]");
            let record_fields = object(record, &record_spot)?;
            only_fields(record_fields, &RECORD_FIELDS, &record_spot)?;
            let kind = string_field(record_fields, "type", &record_spot)?;
            string_or_null_field(record_fields, "id", &record_spot)?;
            let id = match required(record_fields, "id", &record_spot)? {
                Value::String(text) => Some(text.clone()),
                _ => None,
            };
            let body = object_field(record_fields, "body", &record_spot)?.clone();
            parsed.push(LibRecord {
                kind,
                id,
                body,
                where_: record_spot,
            });
        }
        documents.push(LibraryDoc {
            doc_type,
            uuid,
            records: parsed,
        });
    }
    Ok(documents)
}

// ------------------------------------------------------------------ library

/// The three library tables this domain answers. A repeated key keeps the last
/// value (the position of an object key is the canonicaliser's, not the
/// reading's: `serde_json` states object keys sorted, and the Python side
/// rebuilds its dicts from the keys).
#[derive(Default)]
struct Library {
    devices: HashMap<String, DeviceRow>,
    footprints: HashMap<String, String>,
    symbols: HashMap<String, HashMap<String, String>>,
}

struct DeviceRow {
    title: String,
    attributes: Map<String, Value>,
}

/// One `[number, name]` pair of the two-phase SYMBOL walk.
#[derive(Default)]
struct PinSlot {
    number: String,
    name: String,
}

impl PinSlot {
    fn field_mut(&mut self, index: usize) -> &mut String {
        if index == 0 {
            &mut self.number
        } else {
            &mut self.name
        }
    }
}

/// The last META record of one document, or `None` when it states none — the
/// whole document then contributes nothing, exactly like the Python walk that
/// assigns only inside the `type == "META"` branch.
fn last_meta(doc: &LibraryDoc) -> Option<&LibRecord> {
    doc.records.iter().rfind(|record| record.kind == "META")
}

/// `symbol_pin_names`'s two phases for one SYMBOL document: `None` when the
/// table would be empty (the document stated no PIN, or no pair has both a
/// number and a name), which the caller must not confuse with 「clear it」.
fn symbol_table(doc: &LibraryDoc) -> Result<Option<HashMap<String, String>>> {
    let mut slots: Vec<PinSlot> = Vec::new();
    let mut at: HashMap<String, usize> = HashMap::new();
    let mut indexed = false;
    for record in &doc.records {
        if record.kind != "PIN" {
            continue;
        }
        let index = slots.len();
        slots.push(PinSlot::default());
        indexed = true;
        // Both spellings, the record's own id first: `setdefault`, so the first
        // PIN to claim a key keeps it.
        if let Some(id) = record.id.as_deref().filter(|id| !id.is_empty()) {
            at.entry(id.to_owned()).or_insert(index);
        }
        at.entry(e_key(&record.body, &record.where_)?)
            .or_insert(index);
    }
    if !indexed {
        return Ok(None);
    }

    let mut open: Option<usize> = None;
    for record in &doc.records {
        match record.kind.as_str() {
            "PIN" => {
                // `str(record.id or "")` first, `e<zIndex>` second: a PIN whose
                // id names nothing this walk indexed falls back to the ref key.
                let own = record
                    .id
                    .as_deref()
                    .filter(|id| !id.is_empty())
                    .and_then(|id| at.get(id).copied());
                let ref_key = e_key(&record.body, &record.where_)?;
                open = own.or_else(|| at.get(&ref_key).copied());
            }
            "ATTR" => {
                let key = str_or_empty(&record.body, "key", &record.where_)?;
                if key != PIN_NUMBER_KEY && key != PIN_NAME_KEY {
                    // `Pin Type` and every other attribute are not read.
                    continue;
                }
                let Some(value) = pin_attr_value(&record.body, &record.where_)? else {
                    continue;
                };
                let index = usize::from(key == PIN_NAME_KEY);
                let parent = str_or_empty(&record.body, "parentId", &record.where_)?;
                // A `parentId` that hits a slot is used **only** as that slot: it
                // never falls back to the open run, even when the field it would
                // write is already taken.
                let slot = at.get(&parent).copied().or(open);
                if let Some(slot) = slot {
                    let cell = slots[slot].field_mut(index);
                    if cell.is_empty() {
                        *cell = value;
                    }
                }
            }
            _ => {}
        }
    }

    let mut table: HashMap<String, String> = HashMap::new();
    for slot in &slots {
        if !slot.number.is_empty() && !slot.name.is_empty() {
            // A repeated number takes the last name (`{}` comprehension order).
            table.insert(slot.number.clone(), slot.name.clone());
        }
    }
    Ok((!table.is_empty()).then_some(table))
}

fn library_of(documents: &[LibraryDoc]) -> Result<Map<String, Value>> {
    let mut library = Library::default();
    for doc in documents {
        match doc.doc_type.as_str() {
            "DEVICE" => {
                // `document.uuid is None` only: the empty string is a legal key.
                let Some(uuid) = doc.uuid.as_ref() else {
                    continue;
                };
                let Some(meta) = last_meta(doc) else {
                    continue;
                };
                let title = str_or_empty(&meta.body, "title", &meta.where_)?;
                let attributes = optional_object(&meta.body, "attributes", &meta.where_)?;
                library
                    .devices
                    .insert(uuid.clone(), DeviceRow { title, attributes });
            }
            "FOOTPRINT" => {
                let Some(uuid) = doc.uuid.as_ref() else {
                    continue;
                };
                let Some(meta) = last_meta(doc) else {
                    continue;
                };
                let title = str_or_empty(&meta.body, "title", &meta.where_)?;
                library.footprints.insert(uuid.clone(), title);
            }
            _ => {
                // `if not uuid`: `None` **and** the empty string are both skipped.
                let uuid = doc.uuid.as_ref().filter(|uuid| !uuid.is_empty());
                let Some(uuid) = uuid else {
                    continue;
                };
                if let Some(table) = symbol_table(doc)? {
                    library.symbols.insert(uuid.clone(), table);
                }
            }
        }
    }

    let mut devices = Map::new();
    for (uuid, row) in library.devices {
        devices.insert(
            uuid,
            json!({"title": row.title, "attributes": row.attributes}),
        );
    }
    let footprints: Map<String, Value> = library
        .footprints
        .into_iter()
        .map(|(uuid, title)| (uuid, Value::String(title)))
        .collect();
    let symbols: Map<String, Value> = library
        .symbols
        .into_iter()
        .map(|(uuid, table)| {
            let table: Map<String, Value> = table
                .into_iter()
                .map(|(number, name)| (number, Value::String(name)))
                .collect();
            (uuid, Value::Object(table))
        })
        .collect();
    let mut library = Map::new();
    library.insert("devices".to_owned(), Value::Object(devices));
    library.insert("footprints".to_owned(), Value::Object(footprints));
    library.insert("symbols".to_owned(), Value::Object(symbols));
    Ok(library)
}

// ---------------------------------------------------------------- documents

/// One document's request: the id, the identity to echo, and the five input
/// tables. Everything is borrowed from the request — a second copy of a table is
/// exactly the divergence this batch exists to remove.
struct DocumentRequest<'a> {
    query_id: String,
    identity: &'a Value,
    project: &'a Value,
    placements: &'a Vec<Value>,
    pads: &'a Vec<Value>,
    pad_nets: &'a Vec<Value>,
    /// Parsed once, in the ceiling pre-pass, so the semantics walk reads the
    /// same rows the ceiling counted.
    library: Vec<LibraryDoc>,
    where_: String,
}

/// One document's validated header: the `queryId`, the identity to echo and the
/// four `PcbContext` inputs — everything `pcb-declarations`, `pcb-connectivity`
/// and `pcb-design` state identically.
///
/// `pub(crate)` because 621D5's stream domain reads the same header: a domain
/// that spelled its own queryId/identity/table checks would be a second copy of
/// an input contract three domains already share.
pub(crate) struct DocumentHeader<'a> {
    pub(crate) query_id: String,
    pub(crate) identity: &'a Value,
    pub(crate) project: &'a Value,
    pub(crate) placements: &'a Vec<Value>,
    pub(crate) pads: &'a Vec<Value>,
    pub(crate) pad_nets: &'a Vec<Value>,
    /// The request's own `designInput` object, left to the caller only for the
    /// one field its domain states differently (`records` here, `text` there).
    pub(crate) design_input: &'a Map<String, Value>,
    pub(crate) where_: String,
}

pub(crate) fn document_header<'a>(
    value: &'a Value,
    index: usize,
    seen: &mut Vec<String>,
) -> Result<DocumentHeader<'a>> {
    let where_ = format!("documents[{index}]");
    let fields = object(value, &where_)?;
    only_fields(fields, &DOCUMENT_FIELDS, &where_)?;
    let query_id = query_id(fields, &where_)?;
    if seen.contains(&query_id) {
        return Err(shape(format!(
            "{where_}.queryId {query_id:?} repeats an earlier queryId in this request; \
             queryId is case-sensitive and must be unique"
        )));
    }
    seen.push(query_id.clone());
    let identity = required(fields, "identity", &where_)?;
    let identity_fields = object(identity, &format!("{where_}.identity"))?;
    only_fields(
        identity_fields,
        &IDENTITY_FIELDS,
        &format!("{where_}.identity"),
    )?;
    // `source`/`boardUuid` are strings; `boardUuid` may be empty (no host
    // identity) but is never invented from a title, a position or a hash.
    for key in ["source", "boardUuid"] {
        string_field(identity_fields, key, &format!("{where_}.identity"))?;
    }
    for key in ["title", "editVersion"] {
        string_or_null_field(identity_fields, key, &format!("{where_}.identity"))?;
    }

    let design_input_spot = format!("{where_}.designInput");
    let design_input = object_field(fields, "designInput", &where_)?;
    only_fields(design_input, &DESIGN_INPUT_FIELDS, &design_input_spot)?;
    let project = required(design_input, "project", &design_input_spot)?;
    object(project, &format!("{design_input_spot}.project"))?;
    let mut tables: Vec<&'a Vec<Value>> = Vec::with_capacity(3);
    for key in ["placements", "pads", "padNets"] {
        let spot = format!("{design_input_spot}.{key}");
        tables.push(array(
            required(design_input, key, &design_input_spot)?,
            &spot,
        )?);
    }
    let [placements, pads, pad_nets] =
        <[&Vec<Value>; 3]>::try_from(tables).expect("three tables are read from a three-key walk");

    Ok(DocumentHeader {
        query_id,
        identity,
        project,
        placements,
        pads,
        pad_nets,
        design_input,
        where_: design_input_spot,
    })
}

fn document_request<'a>(
    value: &'a Value,
    index: usize,
    seen: &mut Vec<String>,
) -> Result<DocumentRequest<'a>> {
    let header = document_header(value, index, seen)?;
    let library_spot = format!("{}.libraryDocuments", header.where_);
    let library_rows = array(
        required(header.design_input, "libraryDocuments", &header.where_)?,
        &library_spot,
    )?;
    Ok(DocumentRequest {
        query_id: header.query_id,
        identity: header.identity,
        project: header.project,
        placements: header.placements,
        pads: header.pads,
        pad_nets: header.pad_nets,
        library: library_documents(library_rows, &header.where_)?,
        where_: header.where_,
    })
}

/// The work items one document states: every row the projection would read,
/// library records included. Computed before any record's meaning is read.
fn work_items(request: &DocumentRequest<'_>) -> usize {
    request.placements.len()
        + request.pads.len()
        + request.pad_nets.len()
        + request
            .library
            .iter()
            .map(|document| document.records.len())
            .sum::<usize>()
}

/// The two halves one document's answer carries — the `library` and the
/// `design` assembled from **that** library — built here once.
///
/// 621D4 (canonical records) and 621D5 (surviving record text) state exactly the
/// same two halves, so both transports come through this one door: a second
/// library reading or a design assembled from tables the library did not come
/// from is the divergence the two batches exist to remove.
pub(crate) fn normalized(
    project: &Value,
    placements: &[Value],
    pads: &[Value],
    pad_nets: &[Value],
    documents: &[LibraryDoc],
    where_: &str,
) -> Result<(Value, Value)> {
    let library = library_of(documents)?;
    // The design is assembled from **this** library, through the one
    // connectivity assembler: a second copy of the tables is exactly what the
    // public API and the model must not disagree about.
    let design = crate::connectivity::design_of_library(
        project, placements, pads, pad_nets, &library, where_,
    )?;
    Ok((Value::Object(library), design))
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
        Value::String(tag) if tag == PCBDESIGN_DOMAIN => {}
        Value::String(tag) => {
            return Err(shape(format!(
                "domain {tag:?} is not projected by this version; this version projects \
                 {PCBDESIGN_DOMAIN:?} here, and a new domain needs its own versioned fields"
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
    let mut requests = Vec::with_capacity(documents.len());
    let mut items: u128 = 0;
    for (index, document) in documents.iter().enumerate() {
        let request = document_request(document, index, &mut seen)?;
        items += work_items(&request) as u128;
        requests.push(request);
    }
    if items > PCBDESIGN_WORK_ITEM_LIMIT as u128 {
        return Err(shape(format!(
            "a canonical-model request states {items} work items, over the \
             {PCBDESIGN_WORK_ITEM_LIMIT} work item limit"
        )));
    }

    let mut results: Vec<Value> = Vec::with_capacity(requests.len());
    for request in requests {
        let (library, design) = normalized(
            request.project,
            request.placements,
            request.pads,
            request.pad_nets,
            &request.library,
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
        "domain": PCBDESIGN_DOMAIN,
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
