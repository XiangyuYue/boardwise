//! The canonical model, first domain: PCB declarations — 621D2.
//!
//! The Python side still owns the container, the `.epru` line framing and
//! `parse_id_tuple`; this module owns one thing only: the **declaration
//! projection** from already-normalised `LAYER` / `LAYER_PHYS` / `NET` records to
//! the three tables `core.geometry` states as dataclasses
//! (`LayerInfo`, `StackupEntry`, `NetMeta`), so that
//! `core.highspeed.identify_diff_pairs` and `core.measure.read_stackup` can read
//! them from a canonical document instead of re-parsing the archive.
//!
//! Three rules carry the contract (`tasks/621d2_canonical_model.md` §2–§4):
//!
//! 1. **The shape is closed.** root states only `schema`/`domain`/`documents`, a
//!    document only `queryId`/`identity`/`records`, an identity only
//!    `source`/`boardUuid`/`title`/`editVersion`, a record only `kind`/`key`/`body`.
//!    An unknown key is refused by name rather than ignored, and one bad record
//!    refuses the **whole batch**: no truncation, no partial answer, no silent
//!    fallback to Python. `queryId` is unique and the results keep the request's
//!    order; `identity` is echoed **verbatim** (cloned, never re-derived), because
//!    a model that invents a host identity is worse than no model.
//! 2. **Every column keeps the Python reading it had.** `thickness` and the two
//!    dielectric columns go through `parsers/epru.py:_as_float` and
//!    `_positive_or_none` (a zero or a negative is 「未声明」 → `null`, never
//!    `0.0`), `zIndex` through `int(_as_float(...))` (truncation toward zero),
//!    `diffPair`/`equalLengthGroup` through `_net_name` (`None` → `null`,
//!    otherwise `str().strip()`, empty → `null`), `diffPositive` through
//!    `_bool_or_none` (only a raw JSON bool; a string `"false"` is `null`, never
//!    `true`). `layerName`/`layerType`/`material` are `str(value or "")`.
//! 3. **A duplicate is a position and a value, not a second row.** `layers` and
//!    `netMeta` are Python dicts, so a repeated id keeps the **first** position
//!    and the **last** value; `stackup` is a list sorted by `zIndex` with a
//!    **stable** sort, so two entries at one `zIndex` keep file order. `body` is
//!    required and is the raw record object: the empty body the Python walk skips
//!    is dropped before the request is built, so it is never a 「declares
//!    nothing」 record here.
//!
//! EasyEDA declares nothing for `netClass`/`declaredDiffWidth`/`declaredDiffGap`;
//! they stay in the canonical row as `null` because the shared `NetMeta` has them
//! for KiCad's sake, not because this domain reads them. No length is converted:
//! `thickness` stays in mils, as the dataclass says.
//!
//! `project_json` is the production entry point: the body on stdin, the canonical
//! document on stdout, and **no disk read of any kind** — no schema file, no case
//! book, no repository root — so the answer depends on the bytes it was given.
//! Ceilings are refused before any record is read: [`MODEL_DOCUMENT_LIMIT`]
//! documents, [`MODEL_RECORD_LIMIT`] records and [`MODEL_INPUT_LIMIT_BYTES`]
//! bytes (64 MiB). An empty `documents` array is a legal empty answer; a document
//! with an empty `records` array is three empty declaration tables.

use std::collections::HashMap;

use serde_json::{Map, Value, json};

use crate::{ContractError, Result};

/// Input tag of one canonical-model request.
pub const MODEL_INPUT_SCHEMA: &str = "boardwise.canonical-model-input/1";

/// Output tag of one canonical-model projection.
pub const MODEL_SCHEMA: &str = "boardwise.canonical-model/1";

/// The one domain this version projects. Another domain is refused by name: a
/// new domain needs its own tag and its own versioned fields, never an optional
/// field bolted onto this one.
pub const MODEL_DOMAIN: &str = "pcb-declarations";

/// The largest body [`project_json`] will read: 64 MiB (a refusal, never a
/// truncation).
pub const MODEL_INPUT_LIMIT_BYTES: usize = 64 * 1024 * 1024;

/// The most documents one request may carry: 4096.
pub const MODEL_DOCUMENT_LIMIT: usize = 4096;

/// The most declaration records one request may carry, over all its documents:
/// 262 144.
pub const MODEL_RECORD_LIMIT: usize = 262_144;

const ROOT_FIELDS: [&str; 3] = ["schema", "domain", "documents"];
const DOCUMENT_FIELDS: [&str; 3] = ["queryId", "identity", "records"];
const IDENTITY_FIELDS: [&str; 4] = ["source", "boardUuid", "title", "editVersion"];
const RECORD_FIELDS: [&str; 3] = ["kind", "key", "body"];
const KINDS: [&str; 3] = ["layer", "stackup", "net"];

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

/// A field that is a string or an explicit `null`: `title`/`editVersion` state
/// 「unknown」 as `null`, never as `""` or `0`.
fn string_or_null_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<()> {
    let value = required(object, key, where_)?;
    match value {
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

/// `parsers/epru.py:_as_float(value)` — and its two surprising arms.
///
/// `None` and a boolean are the **default** (`0.0`), a list or an object falls
/// through `float(str(value))`'s `ValueError` to the same default, and a string
/// is parsed as Python's `float()` parses it. The `0.0` arms are not this
/// module's invention: `_as_float` is what `LAYER_PHYS` columns are read with, so
/// a bool or a missing key has always meant zero there — refusing it here would
/// not make the model stricter, it would make it disagree with the board the
/// Python side already reads.
///
/// What is refused is a value with **no finite reading** (`"inf"`, a literal that
/// overflows): §2 of the task book requires every number in the canonical model to
/// be finite, so an input that would have to be written as `Infinity` refuses the
/// batch instead.
fn as_float(value: Option<&Value>, where_: &str) -> Result<f64> {
    let number = match value {
        None | Some(Value::Null) | Some(Value::Bool(_)) => return Ok(0.0),
        Some(Value::Number(number)) => crate::number_as_f64(number).unwrap_or(f64::NAN),
        Some(Value::String(text)) => match python_float_of_str(text) {
            Some(number) => number,
            // `float(str(value))` raising `ValueError` is the default, not a
            // refusal.
            None => return Ok(0.0),
        },
        Some(Value::Array(_) | Value::Object(_)) => return Ok(0.0),
    };
    if !number.is_finite() {
        return Err(shape(format!(
            "{where_} has no finite value ({}); every number in the canonical model \
             must be finite",
            canonical_hint(value.expect("a number comes from a value"))
        )));
    }
    Ok(number)
}

/// Python's `float(str)` on one string: surrounding whitespace ignored, the
/// `inf`/`infinity`/`nan` words (any case, either sign) accepted, and a single
/// underscore allowed between two digits. Anything else is `None` — which the
/// caller reads as `_as_float`'s default, exactly like Python's `ValueError`.
fn python_float_of_str(text: &str) -> Option<f64> {
    let trimmed = text.trim_matches(crate::python_whitespace);
    if trimmed.is_empty() {
        return None;
    }
    let (negative, body) = match trimmed.as_bytes()[0] {
        b'-' => (true, &trimmed[1..]),
        b'+' => (false, &trimmed[1..]),
        _ => (false, trimmed),
    };
    let lower = body.to_ascii_lowercase();
    if lower == "inf" || lower == "infinity" {
        return Some(if negative {
            f64::NEG_INFINITY
        } else {
            f64::INFINITY
        });
    }
    if lower == "nan" {
        return Some(f64::NAN);
    }
    let cleaned = if trimmed.contains('_') {
        let bytes = trimmed.as_bytes();
        for (index, byte) in bytes.iter().enumerate() {
            if *byte != b'_' {
                continue;
            }
            let before = index.checked_sub(1).and_then(|i| bytes.get(i));
            let after = bytes.get(index + 1);
            let digit = |byte: Option<&u8>| byte.is_some_and(u8::is_ascii_digit);
            if !digit(before) || !digit(after) {
                return None;
            }
        }
        trimmed.replace('_', "")
    } else {
        trimmed.to_owned()
    };
    cleaned.parse::<f64>().ok()
}

/// `int(_as_float(value))`: truncation toward zero, refused when the result has
/// no `i64` spelling (a `zIndex` of `1e300` is a damaged file, not a layer
/// number).
fn truncated_integer(value: f64, where_: &str) -> Result<i64> {
    let truncated = value.trunc();
    if !(-9_223_372_036_854_775_808.0..9_223_372_036_854_775_808.0).contains(&truncated) {
        return Err(shape(format!(
            "{where_} is {value}, which has no integer zIndex spelling"
        )));
    }
    Ok(truncated as i64)
}

/// `_positive_or_none`: a declared physical quantity, or `None` when the file
/// stated none. Zero and negatives are 「未声明」 — never `0.0`.
fn positive_or_none(value: Option<&Value>, where_: &str) -> Result<Option<f64>> {
    let number = as_float(value, where_)?;
    Ok((number > 0.0).then_some(number))
}

/// `_bool_or_none`: only a real JSON bool; `"false"` is `None`, never `true`.
fn bool_or_none(value: Option<&Value>) -> Option<bool> {
    match value {
        Some(Value::Bool(flag)) => Some(*flag),
        _ => None,
    }
}

/// Python's `str(value)` for the scalar a body field may hold. A container is
/// refused rather than spelled `"[...]"`: no fixture states one, and a name that
/// is a list is a damaged file, not a declaration.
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
            "{where_} is {} ({}), which has no name spelling",
            canonical_hint(value),
            type_name(value)
        ))),
    }
}

/// `str(body.get(key) or "")` — the reading `LAYER.layerName`, `LAYER.layerType`
/// and `LAYER_PHYS.material` have always had: a falsy value (absent, `null`,
/// `false`, `0`, `""`) is the empty string, an empty list or object likewise.
fn str_or_empty(body: &Map<String, Value>, key: &str, where_: &str) -> Result<String> {
    match body.get(key) {
        None => Ok(String::new()),
        Some(value) if !crate::python_truthy(value) => Ok(String::new()),
        Some(value) => python_str(value, &format!("{where_}.{key}")),
    }
}

/// `_net_name`: `None` → `null`, otherwise `str(value).strip()`, empty → `null`.
fn net_name(value: Option<&Value>, where_: &str) -> Result<Option<String>> {
    let text = match value {
        None | Some(Value::Null) => return Ok(None),
        Some(value) => python_str(value, where_)?,
    };
    let stripped = text.trim_matches(crate::python_whitespace);
    Ok((!stripped.is_empty()).then(|| stripped.to_owned()))
}

// ------------------------------------------------------------- declarations

/// One `LAYER` record's row.
#[derive(Clone, Debug, PartialEq)]
struct LayerRow {
    layer_id: i64,
    name: String,
    layer_type: String,
}

/// One `LAYER_PHYS` record's row. `thickness` is mils; the two dielectric
/// columns are `Some` only for a declared positive value.
#[derive(Clone, Debug, PartialEq)]
struct StackupRow {
    layer_id: i64,
    z_index: i64,
    material: String,
    thickness: f64,
    permittivity: Option<f64>,
    loss_tangent: Option<f64>,
}

/// One `NET` record's row.
#[derive(Clone, Debug, PartialEq)]
struct NetRow {
    name: String,
    diff_pair: Option<String>,
    diff_positive: Option<bool>,
    equal_length_group: Option<String>,
}

/// The three tables, as they are built: insertion order with an index, so a
/// repeated key keeps its **first** position and takes the **last** value.
#[derive(Debug, Default)]
struct Declarations {
    layers: Vec<(i64, LayerRow)>,
    layer_at: HashMap<i64, usize>,
    stackup: Vec<StackupRow>,
    net_meta: Vec<(String, NetRow)>,
    net_at: HashMap<String, usize>,
}

impl Declarations {
    fn push_layer(&mut self, row: LayerRow) {
        match self.layer_at.get(&row.layer_id) {
            Some(position) => self.layers[*position].1 = row,
            None => {
                self.layer_at.insert(row.layer_id, self.layers.len());
                self.layers.push((row.layer_id, row));
            }
        }
    }

    fn push_net(&mut self, row: NetRow) {
        match self.net_at.get(&row.name) {
            Some(position) => self.net_meta[*position].1 = row,
            None => {
                self.net_at.insert(row.name.clone(), self.net_meta.len());
                self.net_meta.push((row.name.clone(), row));
            }
        }
    }

    /// `stackup` is a list sorted by `zIndex`; the sort is stable, so two rows at
    /// one `zIndex` keep file order. Only the *order* is meaningful — the older
    /// fixture's legacy scale (copper at 4 and 6) sorts the same way.
    fn into_json(self) -> Value {
        let mut stackup = self.stackup;
        stackup.sort_by_key(|row| row.z_index);
        let layers: Vec<Value> = self
            .layers
            .iter()
            .map(|(_, row)| {
                json!({
                    "layerId": row.layer_id,
                    "name": row.name,
                    "layerType": row.layer_type,
                })
            })
            .collect();
        let stackup: Vec<Value> = stackup
            .iter()
            .map(|row| {
                json!({
                    "layerId": row.layer_id,
                    "zIndex": row.z_index,
                    "material": row.material,
                    "thickness": row.thickness,
                    "permittivity": option_json(row.permittivity),
                    "lossTangent": option_json(row.loss_tangent),
                })
            })
            .collect();
        let net_meta: Vec<Value> = self
            .net_meta
            .iter()
            .map(|(_, row)| {
                json!({
                    "name": row.name,
                    "diffPair": option_json(row.diff_pair.clone()),
                    "diffPositive": option_json(row.diff_positive),
                    "equalLengthGroup": option_json(row.equal_length_group.clone()),
                    // EasyEDA declares none of these three; they are stated as
                    // null because the shared NetMeta carries them for KiCad.
                    "netClass": Value::Null,
                    "declaredDiffWidth": Value::Null,
                    "declaredDiffGap": Value::Null,
                })
            })
            .collect();
        json!({
            "layers": layers,
            "stackup": stackup,
            "netMeta": net_meta,
        })
    }
}

/// `Some(value)` → that value, `None` → `null` (a missing column is stated, not
/// omitted: the row's fields are closed).
fn option_json<T: serde::Serialize>(value: Option<T>) -> Value {
    match value {
        Some(value) => serde_json::to_value(value).unwrap_or(Value::Null),
        None => Value::Null,
    }
}

// ------------------------------------------------------------------ records

/// `body` is **required and must be the raw record object**. The empty body
/// `parse_pcb_context` skips is dropped by `core.modeljson` before the request is
/// built, so it never reaches this surface: a missing or `null` body is a request
/// this domain cannot express, not a row that 「declares nothing」.
fn record_into(declarations: &mut Declarations, value: &Value, where_: &str) -> Result<()> {
    let fields = object(value, where_)?;
    only_fields(fields, &RECORD_FIELDS, where_)?;
    let kind = string_field(fields, "kind", where_)?;
    if !KINDS.contains(&kind.as_str()) {
        return Err(shape(format!(
            "{where_}.kind is {kind:?}; this domain reads {} only",
            KINDS.join("/")
        )));
    }
    // The key is a typed contract field, so a boolean is refused here even
    // though `_as_float` would read one as 0.0 inside a body: `parse_id_tuple`
    // hands over a real integer (layer/stackup) or a real name (net).
    let key = required(fields, "key", where_)?;
    // `body` is required and is the raw record object. The empty body
    // `parse_pcb_context` skips never reaches this surface — `core.modeljson`
    // drops it while building the request — so a missing or null `body` here is a
    // request this domain cannot express, not a quiet 「declares nothing」.
    let body = object(required(fields, "body", where_)?, &format!("{where_}.body"))?;
    match kind.as_str() {
        "layer" => {
            let layer_id = integer_key(key, where_)?;
            let name = str_or_empty(body, "layerName", where_)?;
            let layer_type = str_or_empty(body, "layerType", where_)?;
            declarations.push_layer(LayerRow {
                layer_id,
                name,
                layer_type,
            });
        }
        "stackup" => {
            let layer_id = integer_key(key, where_)?;
            let z_index = truncated_integer(
                as_float(body.get("zIndex"), &format!("{where_}.body.zIndex"))?,
                &format!("{where_}.body.zIndex"),
            )?;
            let material = str_or_empty(body, "material", where_)?;
            let thickness = as_float(body.get("thickness"), &format!("{where_}.body.thickness"))?;
            let permittivity = positive_or_none(
                body.get("permittivity"),
                &format!("{where_}.body.permittivity"),
            )?;
            let loss_tangent = positive_or_none(
                body.get("lossTangent"),
                &format!("{where_}.body.lossTangent"),
            )?;
            declarations.stackup.push(StackupRow {
                layer_id,
                z_index,
                material,
                thickness,
                permittivity,
                loss_tangent,
            });
        }
        _ => {
            let name = match key {
                Value::String(text) if !text.is_empty() => text.clone(),
                other => {
                    return Err(shape(format!(
                        "{where_}.key of a net record must be a non-empty JSON string, got {} ({})",
                        canonical_hint(other),
                        type_name(other)
                    )));
                }
            };
            let diff_pair = net_name(
                body.get("differentialName"),
                &format!("{where_}.body.differentialName"),
            )?;
            let diff_positive = bool_or_none(body.get("isPositiveNet"));
            let equal_length_group = net_name(
                body.get("equalLengthGroupName"),
                &format!("{where_}.body.equalLengthGroupName"),
            )?;
            declarations.push_net(NetRow {
                name,
                diff_pair,
                diff_positive,
                equal_length_group,
            });
        }
    }
    Ok(())
}

fn integer_key(key: &Value, where_: &str) -> Result<i64> {
    match key {
        Value::Number(number) => number.as_i64().ok_or_else(|| {
            shape(format!(
                "{where_}.key of a layer/stackup record must be a JSON integer, got {} ({})",
                canonical_hint(key),
                type_name(key)
            ))
        }),
        other => Err(shape(format!(
            "{where_}.key of a layer/stackup record must be a JSON integer, got {} ({})",
            canonical_hint(other),
            type_name(other)
        ))),
    }
}

/// Project one document's declaration records into the three tables — the D2
/// reading, in one place.
///
/// `where_` is the **array** path the records sit at (`documents[0].records`),
/// so a refusal names the record: `documents[0].records[7]`. 621D6's `pcb-board`
/// domain states the very same records beside a `designInput` and comes through
/// here too: a domain that walked `kind/key/body` a second time would be a second
/// declaration reading, which is exactly what the migration forbids.
pub(crate) fn declarations_of(records: &[Value], where_: &str) -> Result<Value> {
    let mut declarations = Declarations::default();
    for (record_index, record) in records.iter().enumerate() {
        record_into(
            &mut declarations,
            record,
            &format!("{where_}[{record_index}]"),
        )?;
    }
    Ok(declarations.into_json())
}

// ----------------------------------------------------------------- documents

/// One document's request: the id, the identity to echo, and its records.
struct DocumentRequest<'a> {
    query_id: String,
    identity: &'a Value,
    records: &'a Vec<Value>,
    where_: String,
}

fn document_request<'a>(
    value: &'a Value,
    index: usize,
    seen: &mut Vec<String>,
) -> Result<DocumentRequest<'a>> {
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
    let records = required(fields, "records", &where_)?;
    let records = records.as_array().ok_or_else(|| {
        shape(format!(
            "{where_}.records must be a JSON array, got {} ({})",
            canonical_hint(records),
            type_name(records)
        ))
    })?;
    Ok(DocumentRequest {
        query_id,
        identity,
        records,
        where_,
    })
}

/// Project one **already parsed** canonical-model request.
pub fn project_document(payload: &Value) -> Result<Value> {
    let root = object(payload, "a canonical-model input")?;
    only_fields(root, &ROOT_FIELDS, "a canonical-model input")?;
    match required(root, "schema", "a canonical-model input")? {
        Value::String(tag) if tag == MODEL_INPUT_SCHEMA => {}
        other => {
            return Err(shape(format!(
                "unsupported canonical-model input schema: {}",
                canonical_hint(other)
            )));
        }
    }
    match required(root, "domain", "a canonical-model input")? {
        Value::String(tag) if tag == MODEL_DOMAIN => {}
        Value::String(tag) => {
            return Err(shape(format!(
                "domain {tag:?} is not projected by this version; this version projects \
                 {MODEL_DOMAIN:?} only, and a new domain needs its own versioned fields"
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
    let documents = match required(root, "documents", "a canonical-model input")? {
        Value::Array(documents) => documents,
        other => {
            return Err(shape(format!(
                "a canonical-model input states a documents array, got {} ({})",
                canonical_hint(other),
                type_name(other)
            )));
        }
    };
    // Both ceilings before any record is read: a request that may not be
    // answered in full is not partially answered.
    if documents.len() > MODEL_DOCUMENT_LIMIT {
        return Err(shape(format!(
            "a canonical-model request states {} documents, over the {MODEL_DOCUMENT_LIMIT} \
             document limit",
            documents.len()
        )));
    }
    let mut record_count: u128 = 0;
    for (index, document) in documents.iter().enumerate() {
        let where_ = format!("documents[{index}]");
        let fields = object(document, &where_)?;
        let records = required(fields, "records", &where_)?;
        let records = records.as_array().ok_or_else(|| {
            shape(format!(
                "{where_}.records must be a JSON array, got {} ({})",
                canonical_hint(records),
                type_name(records)
            ))
        })?;
        record_count += records.len() as u128;
    }
    if record_count > MODEL_RECORD_LIMIT as u128 {
        return Err(shape(format!(
            "a canonical-model request states {record_count} declaration records, over the \
             {MODEL_RECORD_LIMIT} record limit"
        )));
    }

    let mut seen: Vec<String> = Vec::with_capacity(documents.len());
    let mut results: Vec<Value> = Vec::with_capacity(documents.len());
    for (index, document) in documents.iter().enumerate() {
        let request = document_request(document, index, &mut seen)?;
        results.push(json!({
            "queryId": request.query_id,
            // Echoed verbatim: a model that re-derived an identity could state a
            // host the request never mentioned.
            "identity": request.identity,
            "declarations": declarations_of(
                request.records,
                &format!("{}.records", request.where_),
            )?,
        }));
    }
    Ok(json!({
        "schema": MODEL_SCHEMA,
        "domain": MODEL_DOMAIN,
        "results": results,
    }))
}

/// Project one **stdin body**: the production entry point.
///
/// The body is capped at [`MODEL_INPUT_LIMIT_BYTES`] before it is parsed, and
/// every number in it must be finite before the projection starts — the same gate
/// `review-math` and `review-geometry` apply. Nothing is read from disk.
///
/// 621D3: one `model` surface, one root tag, three domains. The `domain` string
/// is all that picks between them — `pcb-declarations` keeps the projection
/// below unchanged, `pcb-connectivity` goes to [`crate::connectivity`],
/// `pcb-design` to [`crate::pcb_design`], and every other domain is still
/// refused by name here. Every domain states the same 64 MiB ceiling, so it is
/// enforced once, before the dispatch. 621D5 adds `pcb-design-stream` to
/// [`crate::pcb_design_stream`]: the same library and design, stated as surviving
/// EPRU record text instead of canonical records. 621D6 adds `pcb-board`
/// ([`crate::pcb_board`]): D2's declaration records and D4's `designInput` in one
/// document, answered as declarations + library + design, so a `require` build
/// needs one process instead of two.
pub fn project_json(input: &[u8]) -> Result<Value> {
    if input.len() > MODEL_INPUT_LIMIT_BYTES {
        return Err(shape(format!(
            "canonical-model input is {} bytes, over the {MODEL_INPUT_LIMIT_BYTES} byte limit",
            input.len()
        )));
    }
    let payload: Value = serde_json::from_slice(input)?;
    crate::schema::ensure_finite(&payload)?;
    match payload.get("domain").and_then(Value::as_str) {
        Some(crate::connectivity::CONNECTIVITY_DOMAIN) => {
            return crate::connectivity::project_document(&payload);
        }
        Some(crate::pcb_design::PCBDESIGN_DOMAIN) => {
            return crate::pcb_design::project_document(&payload);
        }
        Some(crate::pcb_design_stream::PCBDESIGNSTREAM_DOMAIN) => {
            return crate::pcb_design_stream::project_document(&payload);
        }
        Some(crate::pcb_board::PCBBOARD_DOMAIN) => {
            return crate::pcb_board::project_document(&payload);
        }
        _ => {}
    }
    project_document(&payload)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn input(records: &str) -> Value {
        json!({
            "schema": MODEL_INPUT_SCHEMA,
            "domain": MODEL_DOMAIN,
            "documents": [{
                "queryId": "pcb0",
                "identity": {
                    "source": "synthetic", "boardUuid": "", "title": null,
                    "editVersion": "4.1.94",
                },
                "records": serde_json::from_str::<Value>(&format!("[{records}]"))
                    .expect("test records are JSON"),
            }],
        })
    }

    fn declarations(records: &str) -> Value {
        let projected = project_document(&input(records)).expect("the records project");
        projected["results"][0]["declarations"].clone()
    }

    #[test]
    fn as_float_keeps_the_python_defaults_and_refuses_non_finite_strings() {
        assert_eq!(as_float(None, "t").expect("absent is zero"), 0.0);
        assert_eq!(
            as_float(Some(&Value::Null), "t").expect("null is zero"),
            0.0
        );
        assert_eq!(
            as_float(Some(&Value::Bool(true)), "t").expect("a bool is the default"),
            0.0
        );
        assert_eq!(
            as_float(Some(&json!([1.5])), "t").expect("a list is the default"),
            0.0
        );
        assert_eq!(
            as_float(Some(&json!(" 0.598 ")), "t").expect("a string is float()ed"),
            0.598
        );
        assert_eq!(
            as_float(Some(&json!("1_0")), "t").expect("one underscore between digits"),
            10.0
        );
        assert_eq!(
            as_float(Some(&json!("not a number")), "t").expect("ValueError is the default"),
            0.0
        );
        assert!(
            as_float(Some(&json!("inf")), "t").is_err(),
            "a non-finite reading is refused, not written as Infinity"
        );
        let overflow = serde_json::from_str::<Value>("1e999").expect("a long literal parses");
        assert!(as_float(Some(&overflow), "t").is_err());
    }

    #[test]
    fn z_index_truncates_toward_zero() {
        assert_eq!(truncated_integer(1002.9, "z").expect("truncates"), 1002);
        assert_eq!(truncated_integer(-3.9, "z").expect("truncates"), -3);
        assert!(truncated_integer(1e300, "z").is_err(), "no i64 spelling");
    }

    #[test]
    fn a_positive_dielectric_is_a_number_and_zero_is_null() {
        let rows = declarations(
            r#"{"kind":"stackup","key":1,"body":{"zIndex":4,"thickness":1.378,"permittivity":0,"lossTangent":-1}},
               {"kind":"stackup","key":2,"body":{"zIndex":5,"thickness":0,"permittivity":"4.5"}}"#,
        );
        let stackup = rows["stackup"].as_array().expect("stackup is an array");
        assert_eq!(stackup[0]["permittivity"], Value::Null);
        assert_eq!(stackup[0]["lossTangent"], Value::Null);
        assert_eq!(stackup[1]["permittivity"], json!(4.5));
        assert_eq!(stackup[1]["thickness"], json!(0.0));
    }

    #[test]
    fn a_record_without_an_object_body_is_refused() {
        let null_body = input(r#"{"kind":"layer","key":1,"body":null}"#);
        let message = format!(
            "{}",
            project_document(&null_body).expect_err("a null body is refused")
        );
        assert!(message.contains("body"), "{message}");
        let missing = input(r#"{"kind":"net","key":"GND"}"#);
        assert!(
            project_document(&missing).is_err(),
            "a missing body is refused"
        );
    }
}
