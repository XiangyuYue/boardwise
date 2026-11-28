//! The canonical model, second domain: PCB DesignModel connectivity — 621D3.
//!
//! The Python side still reads the archive: `PcbContext` (placements, pads,
//! `PAD_NET` pins), `device_metas`, `footprint_titles` and `symbol_pin_names`.
//! This module owns one thing only: the **assembly** of the canonical
//! `DesignModel` from those already-read tables, so that
//! `parsers/epro2_model.py::build_design_model` can consume a canonical document
//! instead of walking the archive again. It is not a claim that the raw
//! EPRU/DEVICE/FOOTPRINT/SYMBOL parsers moved.
//!
//! Three rules carry the contract (`tasks/621d3_design_connectivity.md` §2–§3):
//!
//! 1. **The shape is closed.** root states only `schema`/`domain`/`documents`, a
//!    document only `queryId`/`identity`/`connectivity`, a connectivity block
//!    only `project`/`placements`/`pads`/`padNets`/`devices`/`footprints`/
//!    `symbols`, a placement only `id`/`designator`/`footprint`/`deviceId`/
//!    `attrs`, a pad only `componentId`/`pinNumber`/`net`. An unknown key is
//!    refused by name rather than ignored, and one bad document refuses the
//!    **whole batch**: no truncation, no partial answer, no silent fallback to
//!    Python. Inside `attrs`/`attributes`/`project` the raw business keys are the
//!    board's, not this contract's, and they pass through untouched.
//! 2. **Every row keeps the Python reading it had.** `props` are DEVICE
//!    attributes overridden by `placement.attrs`, and only then do
//!    `Device`/`DeviceTitle`/`Footprint`/`FootprintName` get written;
//!    `value` is `clean(DEVICE.Value) or DEVICE.title`; the footprint name is the
//!    FOOTPRINT title, falling back to `clean(attrs["Origin Footprint"])`;
//!    `clean` is Python's `str(...).strip()` with the five unset literals
//!    (`""`, `"null"`, `"NULL"`, `"None"`, `"-"`) collapsed to the empty string.
//!    A pin's name is only reachable through `placement → DEVICE → Symbol →
//!    SYMBOL`, so a break anywhere in that chain keeps `name=""` (「not
//!    measured」), never an invented name.
//! 3. **A duplicate is a position and a value, not a second row.** Pins are
//!    grouped pads-first then `padNets`, and a repeated pin only fills in a net
//!    the first sighting left `null` (the pad's `null` is 「the pad carried no
//!    net」, not 「unconnected」). Components fold on `designator` exactly like a
//!    Python dict assignment: **first** position, **last** component — and then
//!    the net list is reverse-built from the surviving components, so a folded
//!    designator's pins are the last placement's. `_pin_sort_key` is reproduced:
//!    `int()`-readable numbers first in numeric order, everything else after in
//!    string order, ties keeping their first sighting (a stable sort).
//!
//! EasyEDA declares no duplicate/cross-page/unproven provenance on this path and
//! names no pin wire, so those five fields are stated **empty** rather than
//! omitted: 「this reading proved nothing here」 is the honest answer, and the
//! Python side refuses a response that fills any of them in.
//!
//! `project_json` is the production entry point: the body on stdin, the canonical
//! document on stdout, and **no disk read of any kind**. Ceilings are refused
//! before any row is assembled: [`CONNECTIVITY_DOCUMENT_LIMIT`] documents and
//! [`CONNECTIVITY_WORK_ITEM_LIMIT`] work items (placements + pads + padNets +
//! devices + footprints + symbols + every symbol pin-name entry). An empty
//! `documents` array is a legal empty answer.

use std::collections::{HashMap, HashSet};

use serde_json::{Map, Value, json};

use crate::{ContractError, Result};

/// Input tag of one canonical-model request; shared with `pcb-declarations`.
pub const CONNECTIVITY_INPUT_SCHEMA: &str = "boardwise.canonical-model-input/1";

/// Output tag of one canonical-model projection.
pub const CONNECTIVITY_SCHEMA: &str = "boardwise.canonical-model/1";

/// The domain this module answers. The root tag is shared with `model`, so the
/// `domain` string is what picks the projection.
pub const CONNECTIVITY_DOMAIN: &str = "pcb-connectivity";

/// The largest body the model surface will read: 64 MiB, the same ceiling
/// `model::project_json` applies before it dispatches on the domain.
pub const CONNECTIVITY_INPUT_LIMIT_BYTES: usize = 64 * 1024 * 1024;

/// The most documents one request may carry: 4096.
pub const CONNECTIVITY_DOCUMENT_LIMIT: usize = 4096;

/// The most work items one request may carry, over all its documents: 262 144.
pub const CONNECTIVITY_WORK_ITEM_LIMIT: usize = 262_144;

const ROOT_FIELDS: [&str; 3] = ["schema", "domain", "documents"];
const DOCUMENT_FIELDS: [&str; 3] = ["queryId", "identity", "connectivity"];
const IDENTITY_FIELDS: [&str; 4] = ["source", "boardUuid", "title", "editVersion"];
const CONNECTIVITY_FIELDS: [&str; 7] = [
    "project",
    "placements",
    "pads",
    "padNets",
    "devices",
    "footprints",
    "symbols",
];
const PLACEMENT_FIELDS: [&str; 5] = ["id", "designator", "footprint", "deviceId", "attrs"];
const PAD_FIELDS: [&str; 3] = ["componentId", "pinNumber", "net"];
const DEVICE_FIELDS: [&str; 2] = ["title", "attributes"];

// The DEVICE attribute keys `parsers/epro2_model.py` maps onto first-class
// `Component` fields. Restated here because this module reads the table the
// Python module produced, not the Python module itself.
const ATTR_VALUE: &str = "Value";
const ATTR_LCSC: &str = "Supplier Part";
const ATTR_MANUFACTURER: &str = "Manufacturer";
const ATTR_MPN: &str = "Manufacturer Part";
const ATTR_DATASHEET: &str = "Datasheet";
const ATTR_SYMBOL: &str = "Symbol";
const ATTR_ORIGIN_FOOTPRINT: &str = "Origin Footprint";

/// `_NULL_LITERALS`: the spellings EasyEDA writes where a library attribute is
/// unset. They all read as 「nothing declared」, never as a value.
const NULL_LITERALS: [&str; 5] = ["", "null", "NULL", "None", "-"];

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
    let value = required(fields, key, where_)?;
    object(value, &format!("{where_}.{key}"))
}

/// A field that is a string or an explicit `null`; `Some` only for a string, and
/// an empty string is 「no such pointer」 exactly like `null`.
fn pointer_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<Option<String>> {
    let value = required(object, key, where_)?;
    match value {
        Value::String(text) if !text.is_empty() => Ok(Some(text.clone())),
        Value::String(_) | Value::Null => Ok(None),
        other => Err(shape(format!(
            "{where_}.{key} must be a JSON string or null, got {} ({})",
            canonical_hint(other),
            type_name(other)
        ))),
    }
}

/// `net`: a name, or an explicit `null` for 「this pin carried no net」. An empty
/// string is not a net name and is refused — Python's reader never produces one,
/// and manufacturing one here would put a nameless net into the model.
fn net_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<Option<String>> {
    let value = required(object, key, where_)?;
    match value {
        Value::String(text) if text.is_empty() => Err(shape(format!(
            "{where_}.{key} is the empty string; an unconnected pin states null, \
             and a net name is never invented"
        ))),
        Value::String(text) => Ok(Some(text.clone())),
        Value::Null => Ok(None),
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

/// `_clean(value)`: `None` → `""`, otherwise Python's `str(value).strip()`, and
/// the five unset literals collapse to `""`.
///
/// A list or an object has a Python `str()` spelling too (`"['a']"`), but no
/// board fixture states one as a library attribute value, and a name that is a
/// container is a damaged file: it is refused by name rather than spelled out in
/// a dialect this side would have to keep in step with `str.__repr__` for
/// containers — which would be a silent divergence, not a reading.
fn clean(value: Option<&Value>, where_: &str) -> Result<String> {
    let text = match value {
        None | Some(Value::Null) => String::new(),
        Some(Value::String(text)) => text.clone(),
        Some(Value::Bool(true)) => "True".to_owned(),
        Some(Value::Bool(false)) => "False".to_owned(),
        Some(Value::Number(number)) if number.is_f64() => {
            crate::python_float_repr(crate::number_as_f64(number).unwrap_or(f64::NAN))
        }
        Some(Value::Number(number)) => number.to_string(),
        Some(other @ (Value::Array(_) | Value::Object(_))) => {
            return Err(shape(format!(
                "{where_} is {} ({}), which has no clean reading: a library \
                 attribute value is a scalar, and a container here is a damaged table",
                canonical_hint(other),
                type_name(other)
            )));
        }
    };
    let trimmed = text.trim_matches(crate::python_whitespace);
    Ok(if NULL_LITERALS.contains(&trimmed) {
        String::new()
    } else {
        trimmed.to_owned()
    })
}

/// `_pin_sort_key(number)`: `(0, int(number), "")` for what Python's `int()`
/// reads, `(1, inf, number)` otherwise — so `"2"` sorts before `"10"`, letters
/// sort after every number, and string order decides among the rest.
///
/// Python's `int()` also accepts surrounding whitespace, an optional sign,
/// underscores between digits, and **Unicode decimal digits** (`int("١٢٣")` is
/// 123). The first three are reproduced exactly; the fourth has no table here,
/// and guessing at it would silently reorder pins at the one place a reviewer
/// would never look — so a number that is numeric only in a non-ASCII script is
/// **refused by name** instead.
#[derive(Clone, Debug, PartialEq, Eq)]
enum PinKey {
    /// A Python `int()` reading: the sign and the magnitude's digits, leading
    /// zeros stripped (so `"-0"`, `"0"` and `"000"` are one integer).
    Integer { negative: bool, digits: String },
    /// Everything `int()` refuses, ordered by Python string comparison.
    Text(String),
}

impl PinKey {
    fn rank(&self) -> u8 {
        match self {
            Self::Integer { .. } => 0,
            Self::Text(_) => 1,
        }
    }
}

impl Ord for PinKey {
    fn cmp(&self, other: &Self) -> std::cmp::Ordering {
        use std::cmp::Ordering;

        match (self, other) {
            (
                Self::Integer {
                    negative: left_negative,
                    digits: left,
                },
                Self::Integer {
                    negative: right_negative,
                    digits: right,
                },
            ) => match (left.is_empty(), right.is_empty()) {
                // Zero is neither negative nor positive: `-0` is `0`.
                (true, true) => Ordering::Equal,
                (true, false) => {
                    if *right_negative {
                        Ordering::Greater
                    } else {
                        Ordering::Less
                    }
                }
                (false, true) => {
                    if *left_negative {
                        Ordering::Less
                    } else {
                        Ordering::Greater
                    }
                }
                (false, false) => match (left_negative, right_negative) {
                    (true, true) => left
                        .len()
                        .cmp(&right.len())
                        .then_with(|| right.as_bytes().cmp(left.as_bytes())),
                    (false, false) => left
                        .len()
                        .cmp(&right.len())
                        .then_with(|| left.as_bytes().cmp(right.as_bytes())),
                    (true, false) => Ordering::Less,
                    (false, true) => Ordering::Greater,
                },
            },
            (Self::Text(left), Self::Text(right)) => left.cmp(right),
            (left, right) => left.rank().cmp(&right.rank()),
        }
    }
}

impl PartialOrd for PinKey {
    fn partial_cmp(&self, other: &Self) -> Option<std::cmp::Ordering> {
        Some(self.cmp(other))
    }
}

fn pin_sort_key(number: &str, where_: &str) -> Result<PinKey> {
    let trimmed = number.trim_matches(crate::python_whitespace);
    let (negative, body) = match trimmed.as_bytes().first() {
        Some(b'-') => (true, &trimmed[1..]),
        Some(b'+') => (false, &trimmed[1..]),
        _ => (false, trimmed),
    };
    if body.is_empty() {
        // `int("-")` and `int("")` raise `ValueError`: the string arm, where the
        // key is the number as written (not trimmed).
        return Ok(PinKey::Text(number.to_owned()));
    }
    // `int()` accepts `1_000` and refuses `_1`, `1_` and `1__0`; the refused
    // spellings are a `ValueError`, which is the string arm, not a refusal.
    let digits = if body.contains('_') {
        let bytes = body.as_bytes();
        for (index, byte) in bytes.iter().enumerate() {
            if *byte != b'_' {
                continue;
            }
            let before = index.checked_sub(1).and_then(|i| bytes.get(i));
            let after = bytes.get(index + 1);
            let digit = |byte: Option<&u8>| byte.is_some_and(u8::is_ascii_digit);
            if !digit(before) || !digit(after) {
                return Ok(PinKey::Text(number.to_owned()));
            }
        }
        body.replace('_', "")
    } else {
        body.to_owned()
    };
    if !digits.bytes().all(|byte| byte.is_ascii_digit()) {
        // A non-ASCII character that is numeric in its own script is the one
        // corner this module cannot reproduce: `int()` reads it, string order
        // would not, and a silent reorder is exactly what the contract forbids.
        if let Some(character) = digits.chars().find(|c| !c.is_ascii() && c.is_numeric()) {
            return Err(shape(format!(
                "{where_} is {number:?}, whose non-ASCII numeric character \
                 {character:?} Python's int() reads as a digit; this side cannot \
                 reproduce that order, so the batch is refused rather than sorted \
                 as a string"
            )));
        }
        return Ok(PinKey::Text(number.to_owned()));
    }
    let significant = digits.trim_start_matches('0').to_owned();
    Ok(PinKey::Integer {
        negative: negative && !significant.is_empty(),
        digits: significant,
    })
}

// -------------------------------------------------------------- the request

/// One `COMPONENT` record's placement, as `PcbContext.placements` states it.
#[derive(Debug)]
struct PlacementIn {
    id: String,
    designator: Option<String>,
    footprint: Option<String>,
    device_id: String,
    attrs: Map<String, Value>,
}

/// One pad or one `PAD_NET` row: both are `(componentId, pinNumber, net)`.
#[derive(Debug)]
struct PadIn {
    component_id: String,
    pin_number: String,
    net: Option<String>,
}

/// One DEVICE document's library metadata.
#[derive(Debug)]
struct DeviceIn {
    title: String,
    attributes: Map<String, Value>,
}

/// One document's connectivity tables. Order is the input's throughout: pads
/// before padNets is the one ordering the assembler adds, and it adds it later.
#[derive(Debug)]
struct Tables {
    project: Value,
    placements: Vec<PlacementIn>,
    pads: Vec<PadIn>,
    pad_nets: Vec<PadIn>,
    devices: HashMap<String, DeviceIn>,
    footprints: HashMap<String, String>,
    symbols: HashMap<String, HashMap<String, String>>,
}

fn placement_in(value: &Value, where_: &str) -> Result<PlacementIn> {
    let fields = object(value, where_)?;
    only_fields(fields, &PLACEMENT_FIELDS, where_)?;
    let id = string_field(fields, "id", where_)?;
    let designator = pointer_field(fields, "designator", where_)?;
    let footprint = pointer_field(fields, "footprint", where_)?;
    let device_id = string_field(fields, "deviceId", where_)?;
    let attrs = object_field(fields, "attrs", where_)?.clone();
    Ok(PlacementIn {
        id,
        designator,
        footprint,
        device_id,
        attrs,
    })
}

fn pad_in(value: &Value, where_: &str) -> Result<PadIn> {
    let fields = object(value, where_)?;
    only_fields(fields, &PAD_FIELDS, where_)?;
    Ok(PadIn {
        component_id: string_field(fields, "componentId", where_)?,
        pin_number: string_field(fields, "pinNumber", where_)?,
        net: net_field(fields, "net", where_)?,
    })
}

fn tables_in(fields: &Map<String, Value>, where_: &str) -> Result<Tables> {
    let project = required(fields, "project", where_)?.clone();
    object(&project, &format!("{where_}.project"))?;
    let placements_value = required(fields, "placements", where_)?;
    let placements = array(placements_value, &format!("{where_}.placements"))?
        .iter()
        .enumerate()
        .map(|(index, value)| placement_in(value, &format!("{where_}.placements[{index}]")))
        .collect::<Result<Vec<_>>>()?;
    let table_rows = |key: &str| -> Result<Vec<PadIn>> {
        let spot = format!("{where_}.{key}");
        array(required(fields, key, where_)?, &spot)?
            .iter()
            .enumerate()
            .map(|(index, value)| pad_in(value, &format!("{spot}[{index}]")))
            .collect()
    };
    let pads = table_rows("pads")?;
    let pad_nets = table_rows("padNets")?;

    let devices_spot = format!("{where_}.devices");
    let mut devices = HashMap::new();
    for (uuid, value) in object_field(fields, "devices", where_)? {
        let spot = format!("{devices_spot}[{uuid:?}]");
        let device = object(value, &spot)?;
        only_fields(device, &DEVICE_FIELDS, &spot)?;
        devices.insert(
            uuid.clone(),
            DeviceIn {
                title: string_field(device, "title", &spot)?,
                attributes: object_field(device, "attributes", &spot)?.clone(),
            },
        );
    }

    let footprints_spot = format!("{where_}.footprints");
    let mut footprints = HashMap::new();
    for (uuid, value) in object_field(fields, "footprints", where_)? {
        let title = value.as_str().ok_or_else(|| {
            shape(format!(
                "{footprints_spot}[{uuid:?}] must be a JSON string (the FOOTPRINT \
                 title), got {} ({})",
                canonical_hint(value),
                type_name(value)
            ))
        })?;
        footprints.insert(uuid.clone(), title.to_owned());
    }

    let symbols_spot = format!("{where_}.symbols");
    let mut symbols = HashMap::new();
    for (uuid, value) in object_field(fields, "symbols", where_)? {
        let spot = format!("{symbols_spot}[{uuid:?}]");
        let mut table = HashMap::new();
        for (number, name) in object(value, &spot)? {
            let name = name.as_str().ok_or_else(|| {
                shape(format!(
                    "{spot}[{number:?}] must be a JSON string (the Pin Name), got {} ({})",
                    canonical_hint(name),
                    type_name(name)
                ))
            })?;
            table.insert(number.clone(), name.to_owned());
        }
        symbols.insert(uuid.clone(), table);
    }

    Ok(Tables {
        project,
        placements,
        pads,
        pad_nets,
        devices,
        footprints,
        symbols,
    })
}

// ------------------------------------------------------------ the assembly

/// Placements in `_pin_names_of`'s join: `placement → DEVICE → Symbol → SYMBOL`.
/// A break anywhere in the chain contributes **no** names at all — a lookup can
/// then never mistake the absence of an entry for a name read as empty.
fn pin_names_of(tables: &Tables) -> Result<HashMap<String, HashMap<String, String>>> {
    let mut names = HashMap::new();
    for placement in &tables.placements {
        if placement.device_id.is_empty() {
            continue;
        }
        let Some(device) = tables.devices.get(&placement.device_id) else {
            continue;
        };
        let symbol_uuid = clean(
            device.attributes.get(ATTR_SYMBOL),
            &format!(
                "DEVICE {:?}.attributes[{ATTR_SYMBOL:?}]",
                placement.device_id
            ),
        )?;
        if symbol_uuid.is_empty() {
            continue;
        }
        let Some(table) = tables.symbols.get(&symbol_uuid) else {
            continue;
        };
        if table.is_empty() {
            continue;
        }
        names.insert(placement.id.clone(), table.clone());
    }
    Ok(names)
}

#[derive(Clone)]
struct PinRow {
    number: String,
    name: String,
    net: Option<String>,
}

#[derive(Default)]
struct Bucket {
    pins: Vec<PinRow>,
    seen: HashSet<String>,
}

/// `_group_pins`: `component id -> pins`, pads first, then `PAD_NET` rows.
#[derive(Default)]
struct Grouper {
    order: Vec<String>,
    at: HashMap<String, usize>,
    buckets: Vec<Bucket>,
    names: HashMap<String, HashMap<String, String>>,
}

impl Grouper {
    fn add(&mut self, component_id: &str, number: &str, net: Option<&String>) {
        if number.is_empty() {
            return;
        }
        let index = match self.at.get(component_id) {
            Some(index) => *index,
            None => {
                self.at.insert(component_id.to_owned(), self.order.len());
                self.order.push(component_id.to_owned());
                self.buckets.push(Bucket::default());
                self.buckets.len() - 1
            }
        };
        let bucket = &mut self.buckets[index];
        if bucket.seen.contains(number) {
            // Second sighting: only fill in a net the pad did not carry. The
            // first sighting's name stands — a pin is named once.
            if let Some(net) = net {
                for pin in bucket.pins.iter_mut() {
                    if pin.number == number && pin.net.is_none() {
                        pin.net = Some(net.clone());
                    }
                }
            }
            return;
        }
        bucket.seen.insert(number.to_owned());
        let name = self
            .names
            .get(component_id)
            .and_then(|table| table.get(number))
            .cloned()
            .unwrap_or_default();
        bucket.pins.push(PinRow {
            number: number.to_owned(),
            name,
            net: net.cloned(),
        });
    }

    fn into_sorted(self) -> Result<Vec<(String, Vec<PinRow>)>> {
        let mut rows = Vec::with_capacity(self.order.len());
        for (component_id, mut bucket) in self.order.into_iter().zip(self.buckets) {
            let where_ = format!("component {component_id:?}");
            let mut keyed = Vec::with_capacity(bucket.pins.len());
            for pin in bucket.pins.drain(..) {
                let key = pin_sort_key(&pin.number, &where_)?;
                keyed.push((key, pin));
            }
            // Stable, like Python's `list.sort`: two pins with one sort key keep
            // their first sighting.
            keyed.sort_by(|left, right| left.0.cmp(&right.0));
            rows.push((
                component_id,
                keyed.into_iter().map(|(_, pin)| pin).collect(),
            ));
        }
        Ok(rows)
    }
}

/// One component, as the transport states it.
struct ComponentRow {
    uid: String,
    designator: String,
    value: String,
    footprint: String,
    lcsc_part: String,
    manufacturer: String,
    mpn: String,
    datasheet: String,
    props: Map<String, Value>,
    pins: Vec<PinRow>,
}

impl ComponentRow {
    fn into_json(self) -> Value {
        let pins: Vec<Value> = self
            .pins
            .iter()
            .map(|pin| {
                json!({
                    "number": pin.number,
                    "name": pin.name,
                    "net": option_json(pin.net.clone()),
                })
            })
            .collect();
        json!({
            "uid": self.uid,
            "designator": self.designator,
            "value": self.value,
            "footprint": self.footprint,
            "lcscPart": self.lcsc_part,
            "manufacturer": self.manufacturer,
            "mpn": self.mpn,
            "datasheet": self.datasheet,
            "props": self.props,
            "pins": pins,
            // Reserved intent metadata for the stage-2 generator. Unused today,
            // so this reading proves nothing about either.
            "role": Value::Null,
            "block": Value::Null,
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

fn components_of(
    tables: &Tables,
    pins_by_component: &HashMap<String, Vec<PinRow>>,
) -> Result<Vec<ComponentRow>> {
    // Python dict assignment: a repeated designator keeps its **first** position
    // and takes the **last** component.
    let mut order: Vec<String> = Vec::new();
    let mut at: HashMap<String, usize> = HashMap::new();
    let mut components: Vec<ComponentRow> = Vec::new();
    for placement in &tables.placements {
        let designator = placement
            .designator
            .clone()
            .filter(|text| !text.is_empty())
            .unwrap_or_else(|| placement.id.clone());
        let device = if placement.device_id.is_empty() {
            None
        } else {
            tables.devices.get(&placement.device_id)
        };
        let attributes = device.map(|device| &device.attributes);
        let where_ = format!("document placement {designator:?}");

        let footprint_uuid = placement.footprint.clone();
        let mut footprint_name = footprint_uuid
            .as_ref()
            .and_then(|uuid| tables.footprints.get(uuid))
            .cloned()
            .unwrap_or_default();
        if footprint_name.is_empty() {
            footprint_name = clean(
                placement.attrs.get(ATTR_ORIGIN_FOOTPRINT),
                &format!("{where_}.attrs[\"{ATTR_ORIGIN_FOOTPRINT}\"]"),
            )?;
        }
        let attribute = |key: &str| -> Result<String> {
            clean(
                attributes.and_then(|attributes| attributes.get(key)),
                &format!("{where_}.attributes[{key:?}]"),
            )
        };
        let mut value = attribute(ATTR_VALUE)?;
        if value.is_empty() {
            value = device
                .map(|device| device.title.clone())
                .unwrap_or_default();
        }

        let mut props: Map<String, Value> = attributes.cloned().unwrap_or_default();
        for (key, item) in &placement.attrs {
            props.insert(key.clone(), item.clone());
        }
        props.insert(
            "Device".to_owned(),
            Value::String(placement.device_id.clone()),
        );
        props.insert(
            "DeviceTitle".to_owned(),
            Value::String(
                device
                    .map(|device| device.title.clone())
                    .unwrap_or_default(),
            ),
        );
        props.insert(
            "Footprint".to_owned(),
            Value::String(footprint_uuid.clone().unwrap_or_default()),
        );
        props.insert(
            "FootprintName".to_owned(),
            Value::String(footprint_name.clone()),
        );

        let row = ComponentRow {
            uid: placement.id.clone(),
            designator: designator.clone(),
            value,
            footprint: footprint_name,
            lcsc_part: attribute(ATTR_LCSC)?,
            manufacturer: attribute(ATTR_MANUFACTURER)?,
            mpn: attribute(ATTR_MPN)?,
            datasheet: attribute(ATTR_DATASHEET)?,
            props,
            // `pins_by_component.get(placement.id, [])`: keyed by the **id**, not
            // the designator, so a folded designator takes its own pins.
            pins: pins_by_component
                .get(&placement.id)
                .cloned()
                .unwrap_or_default(),
        };
        match at.get(&designator) {
            Some(index) => components[*index] = row,
            None => {
                at.insert(designator.clone(), order.len());
                order.push(designator);
                components.push(row);
            }
        }
    }
    Ok(components)
}

/// Reverse-build the net list from the final components, in their pin order —
/// identical to the `.enet` path, so a rule sees the same structure either way.
fn nets_of(components: &[ComponentRow]) -> Vec<(String, Vec<(String, String)>)> {
    let mut order: Vec<String> = Vec::new();
    let mut at: HashMap<String, usize> = HashMap::new();
    let mut nets: Vec<(String, Vec<(String, String)>)> = Vec::new();
    for component in components {
        for pin in &component.pins {
            let Some(net_name) = pin.net.as_ref() else {
                continue;
            };
            let index = match at.get(net_name) {
                Some(index) => *index,
                None => {
                    at.insert(net_name.clone(), order.len());
                    order.push(net_name.clone());
                    nets.push((net_name.clone(), Vec::new()));
                    nets.len() - 1
                }
            };
            nets[index]
                .1
                .push((component.designator.clone(), pin.number.clone()));
        }
    }
    nets
}

fn design_of(tables: Tables) -> Result<Value> {
    let names = pin_names_of(&tables)?;
    let mut grouper = Grouper {
        names,
        ..Grouper::default()
    };
    for pad in &tables.pads {
        if pad.component_id.is_empty() {
            // An orphan pad (no placement) builds neither a component nor a net
            // member: it names no part, and a net made of it would be a net this
            // reading cannot attribute.
            continue;
        }
        grouper.add(&pad.component_id, &pad.pin_number, pad.net.as_ref());
    }
    for pad_net in &tables.pad_nets {
        grouper.add(
            &pad_net.component_id,
            &pad_net.pin_number,
            pad_net.net.as_ref(),
        );
    }
    let pins_by_component: HashMap<String, Vec<PinRow>> =
        grouper.into_sorted()?.into_iter().collect();

    let components = components_of(&tables, &pins_by_component)?;
    let nets = nets_of(&components);

    let components: Vec<Value> = components
        .into_iter()
        .map(ComponentRow::into_json)
        .collect();
    let nets: Vec<Value> = nets
        .into_iter()
        .map(|(name, pins)| {
            let pins: Vec<Value> = pins
                .into_iter()
                .map(|(designator, number)| json!([designator, number]))
                .collect();
            json!({"name": name, "pins": pins})
        })
        .collect();
    Ok(json!({
        "components": components,
        "nets": nets,
        // The project block is echoed **verbatim**: paths are not cleaned and no
        // source/version key is added. `raw` states this one key and no other.
        "raw": {"project": tables.project},
        // A PCB document read on its own proves none of these, and names no pin
        // wire: stated empty rather than omitted, so 「nothing proven」 is visible
        // instead of looking like a field the reader forgot. The Python side
        // refuses a response that fills any of them in.
        "duplicateDesignators": [],
        "crossPageDesignators": {},
        "unprovenNets": {},
        "unprovenReasons": {},
        "pinWires": Value::Null,
    }))
}

// ----------------------------------------------------------------- documents

/// One document's request: the id, the identity to echo, and its tables.
struct DocumentRequest<'a> {
    query_id: String,
    identity: &'a Value,
    connectivity: &'a Map<String, Value>,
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
        let value = required(identity_fields, key, &format!("{where_}.identity"))?;
        match value {
            Value::String(_) | Value::Null => {}
            other => {
                return Err(shape(format!(
                    "{where_}.identity.{key} must be a JSON string or null, got {} ({})",
                    canonical_hint(other),
                    type_name(other)
                )));
            }
        }
    }
    let connectivity = object_field(fields, "connectivity", &where_)?;
    only_fields(
        connectivity,
        &CONNECTIVITY_FIELDS,
        &format!("{where_}.connectivity"),
    )?;
    Ok(DocumentRequest {
        query_id,
        identity,
        connectivity,
        where_,
    })
}

/// The work items one connectivity block states: every row the assembler would
/// have to read, symbol pin-name entries included.
fn work_items(connectivity: &Map<String, Value>, where_: &str) -> Result<usize> {
    let mut total = 0usize;
    for key in ["placements", "pads", "padNets"] {
        let spot = format!("{where_}.{key}");
        total += array(required(connectivity, key, where_)?, &spot)?.len();
    }
    total += object_field(connectivity, "devices", where_)?.len();
    total += object_field(connectivity, "footprints", where_)?.len();
    let symbols = object_field(connectivity, "symbols", where_)?;
    total += symbols.len();
    for (uuid, table) in symbols {
        total += object(table, &format!("{where_}.symbols[{uuid:?}]"))?.len();
    }
    // `project` is required too, and this pre-pass is the one place a missing
    // block is caught before any row is read.
    required(connectivity, "project", where_)?;
    Ok(total)
}

/// 621D4: assemble one `DesignModel` from a canonical **library** a batch just
/// built, plus the three `PcbContext` tables.
///
/// This is the one helper `pcb-design` uses, and it adds no reading of its own:
/// it restates the seven-row block `tables_in` already understands and hands it
/// to the same `tables_in` → `design_of` pair, so the library and the model
/// cannot drift into two assemblies. The caller passes the library **it
/// produced**, never a second copy of the Python tables.
pub(crate) fn design_of_library(
    project: &Value,
    placements: &[Value],
    pads: &[Value],
    pad_nets: &[Value],
    library: &Map<String, Value>,
    where_: &str,
) -> Result<Value> {
    let mut connectivity = Map::new();
    connectivity.insert("project".to_owned(), project.clone());
    connectivity.insert("placements".to_owned(), Value::Array(placements.to_vec()));
    connectivity.insert("pads".to_owned(), Value::Array(pads.to_vec()));
    connectivity.insert("padNets".to_owned(), Value::Array(pad_nets.to_vec()));
    for key in ["devices", "footprints", "symbols"] {
        let value = library.get(key).cloned().ok_or_else(|| {
            shape(format!(
                "{where_}.library is missing the {key:?} table; a design is only \
                 assembled from a library this batch produced"
            ))
        })?;
        connectivity.insert(key.to_owned(), value);
    }
    let tables = tables_in(&connectivity, where_)?;
    design_of(tables)
}

/// Project one **already parsed** canonical-model request of this domain.
pub fn project_document(payload: &Value) -> Result<Value> {
    let root = object(payload, "a canonical-model input")?;
    only_fields(root, &ROOT_FIELDS, "a canonical-model input")?;
    match required(root, "schema", "a canonical-model input")? {
        Value::String(tag) if tag == CONNECTIVITY_INPUT_SCHEMA => {}
        other => {
            return Err(shape(format!(
                "unsupported canonical-model input schema: {}",
                canonical_hint(other)
            )));
        }
    }
    match required(root, "domain", "a canonical-model input")? {
        Value::String(tag) if tag == CONNECTIVITY_DOMAIN => {}
        Value::String(tag) => {
            return Err(shape(format!(
                "domain {tag:?} is not projected by this version; this version projects \
                 {CONNECTIVITY_DOMAIN:?} here, and a new domain needs its own versioned fields"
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
    // Both ceilings before any row is assembled: a request that may not be
    // answered in full is not partially answered.
    if documents.len() > CONNECTIVITY_DOCUMENT_LIMIT {
        return Err(shape(format!(
            "a canonical-model request states {} documents, over the {CONNECTIVITY_DOCUMENT_LIMIT} \
             document limit",
            documents.len()
        )));
    }
    let mut seen: Vec<String> = Vec::with_capacity(documents.len());
    let mut requests = Vec::with_capacity(documents.len());
    let mut items: u128 = 0;
    for (index, document) in documents.iter().enumerate() {
        let request = document_request(document, index, &mut seen)?;
        items += work_items(
            request.connectivity,
            &format!("{}.connectivity", request.where_),
        )? as u128;
        requests.push(request);
    }
    if items > CONNECTIVITY_WORK_ITEM_LIMIT as u128 {
        return Err(shape(format!(
            "a canonical-model request states {items} work items, over the \
             {CONNECTIVITY_WORK_ITEM_LIMIT} work item limit"
        )));
    }

    let mut results: Vec<Value> = Vec::with_capacity(requests.len());
    for request in requests {
        let tables = tables_in(
            request.connectivity,
            &format!("{}.connectivity", request.where_),
        )?;
        results.push(json!({
            "queryId": request.query_id,
            // Echoed verbatim: a model that re-derived an identity could state a
            // host the request never mentioned.
            "identity": request.identity,
            "design": design_of(tables)?,
        }));
    }
    Ok(json!({
        "schema": CONNECTIVITY_SCHEMA,
        "domain": CONNECTIVITY_DOMAIN,
        "results": results,
    }))
}

/// Project one **stdin body** of this domain.
///
/// The byte ceiling is the model surface's own: `model::project_json` reads the
/// body under [`CONNECTIVITY_INPUT_LIMIT_BYTES`] and dispatches here on the
/// domain, so this entry point is for a caller that already holds the value —
/// the ceiling is restated, not re-negotiated.
pub fn project_json(input: &[u8]) -> Result<Value> {
    if input.len() > CONNECTIVITY_INPUT_LIMIT_BYTES {
        return Err(shape(format!(
            "canonical-model input is {} bytes, over the {CONNECTIVITY_INPUT_LIMIT_BYTES} \
             byte limit",
            input.len()
        )));
    }
    let payload: Value = serde_json::from_slice(input)?;
    crate::schema::ensure_finite(&payload)?;
    project_document(&payload)
}
