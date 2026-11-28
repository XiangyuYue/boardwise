//! The IPC-2221 arithmetic as **pure functions of a number** — 621A.
//!
//! A field-for-field port of `boardwise.rules.pcb.ipc`'s two pure functions:
//! :func:`required_width_mil` (the ampacity half, `I = k·ΔT^0.44·A^0.725` solved
//! for width) and :func:`required_spacing_mil` (the clearance half, IPC-2221
//! Table 6-1 column B2 plus its arithmetic continuation above 500 V). Nothing
//! here knows what a net is, which net to ask about, or what to say when the
//! answer is missing: that is the two rules' job, and this module is not them.
//! It answers a **batch of declared queries** so a differential case can ask both
//! languages the same arithmetic and compare the projections byte for byte.
//!
//! Three rules carry the whole contract:
//!
//! 1. **The defaults are the Python functions' defaults, spelled once each.**
//!    `inner` is `false` and `thicknessMil` is [`COPPER_THICKNESS_MIL`] (1.378,
//!    1 oz). A missing optional field is the default; an **explicit** one that is
//!    the wrong type, or a thickness that is not greater than 0, is refused by
//!    name — a zero-thickness conductor turns the area-to-width division into a
//!    `ZeroDivisionError` dressed as an answer.
//! 2. **Every early return is ported, not simplified.** A non-positive current
//!    answers 0.0 (there is nothing to carry); a voltage past
//!    [`SPACING_TABLE_MAX_V`] answers `null` rather than the last band's number,
//!    because extrapolating a safety threshold is exactly the quiet invention
//!    this repository refuses; the table keeps its own `<= high` walk, so 15 V
//!    lands on the first band and 30 V on the second.
//! 3. **`displayMil` is a projection, not a field.** It exists so a case can pin
//!    what a reader would see beside the raw value (one decimal place, the
//!    spelling the report's own messages use). It follows the value it
//!    describes: `null` when the arithmetic answers `null`. It is not a new
//!    production finding or report field.

use serde_json::{Map, Value, json};

use crate::{ContractError, Result};

/// Input tag of a declared batch of IPC-2221 queries.
pub const REVIEW_MATH_SAMPLE_SCHEMA: &str = "boardwise.review-math-sample/1";
/// Output tag of the results one such batch projects.
pub const REVIEW_MATH_SCHEMA: &str = "boardwise.review-math/1";
/// The differential case kind that carries such a batch.
pub const SAMPLE_KIND: &str = "review-math-sample";

/// The two operations a query may state, spelled as the functions they call.
pub const WIDTH_OPERATION: &str = "required_width_mil";
pub const SPACING_OPERATION: &str = "required_spacing_mil";

/// The largest body [`project_json`] will read: 4 MiB.
///
/// The production side states at most 4096 queries; this is the byte ceiling
/// that refuses a body built to exhaust memory rather than to ask an arithmetic
/// question. It is a **refusal**, never a truncation: a longer body is not
/// partially answered.
pub const REVIEW_MATH_INPUT_LIMIT_BYTES: usize = 4 * 1024 * 1024;

/// The most queries one request may state: 4096.
///
/// The byte ceiling above is not a query ceiling — a body far under 4 MiB can
/// still name ten thousand tiny width queries — so the count is its own refusal
/// and it lives **here**, in the entry point, not in the caller. It is a
/// **refusal**, never a truncation: a 4097-query request is not answered in
/// part, because a partial answer read as a whole one is exactly the quiet
/// wrong answer this repository refuses.
pub const REVIEW_MATH_QUERY_LIMIT: usize = 4096;

/// The fields each operation takes. A query that states a field belonging to the
/// *other* operation is refused by name rather than read as a default: the JSON
/// Schema subset the contracts use cannot express the discriminated union (no
/// `if`/`then`, `oneOf` or `anyOf`), so this module states it.
const WIDTH_QUERY_FIELDS: [&str; 5] = ["queryId", "operation", "amps", "inner", "thicknessMil"];
const SPACING_QUERY_FIELDS: [&str; 3] = ["queryId", "operation", "differentialVolts"];

/// IPC-2221's `k` for an **external** conductor (see `ipc.OUTER_K`).
pub const OUTER_K: f64 = 0.048;
/// The same constant for an **internal** conductor (see `ipc.INNER_K`).
pub const INNER_K: f64 = 0.024;
/// The temperature rise the current formula is quoted at, in °C.
pub const TEMP_RISE_C: f64 = 10.0;
/// 1 oz copper thickness in mils: the default `thicknessMil`.
pub const COPPER_THICKNESS_MIL: f64 = 1.378;
/// `A = (I / (k·ΔT^0.44))^(1/0.725)` — the relation, as data.
pub const CURRENT_EXPONENT_AREA: f64 = 0.725;
pub const CURRENT_EXPONENT_DELTA_T: f64 = 0.44;

/// IPC-2221 Table 6-1 B2, simplified, as `(vmin, vmax, spacing_mil)`.
pub const VOLTAGE_SPACING_MIL: [(f64, f64, f64); 5] = [
    (0.0, 15.0, 4.0),
    (15.0, 30.0, 4.0),
    (30.0, 150.0, 24.0),
    (150.0, 300.0, 50.0),
    (300.0, 500.0, 100.0),
];

/// Above the table's last band: `+0.005 mm per volt above 500 V`.
pub const SPACING_ABOVE_MAX_BAND_MM_PER_V: f64 = 0.005;
pub const MM_PER_MIL: f64 = 0.0254;
/// The voltage past which the table stops answering: `None`, never a guess.
pub const SPACING_TABLE_MAX_V: f64 = 1000.0;

// ---------------------------------------------------------------------------
// the arithmetic, as pure functions
// ---------------------------------------------------------------------------

/// Track width (mil) that carries `amps` at a 10 °C rise, IPC-2221.
///
/// `A = (I / (k·ΔT^0.44))^(1/0.725)` followed by `width = A / thickness`. The
/// arithmetic is written in the same order and with the same operators as
/// `ipc.required_width_mil`, so the two spellings agree bit for bit as far as
/// the platform's `pow` allows: 3 A external 1 oz is 53.8 mil, internal 140.0.
///
/// A non-positive current has no required width (there is nothing to carry) and
/// answers 0.0, the same early return Python takes.
pub fn required_width_mil(amps: f64, inner: bool, thickness_mil: f64) -> f64 {
    if amps <= 0.0 {
        return 0.0;
    }
    let k = if inner { INNER_K } else { OUTER_K };
    let area =
        (amps / (k * TEMP_RISE_C.powf(CURRENT_EXPONENT_DELTA_T))).powf(1.0 / CURRENT_EXPONENT_AREA);
    area / thickness_mil
}

/// Minimum conductor spacing (mil) at a voltage difference, or `None`.
///
/// `None` means the simplified table does not answer this: the pair is above
/// [`SPACING_TABLE_MAX_V`], where the standard's arithmetic continuation is a
/// stretch and IEC 60950 is the authority. A negative difference is read as its
/// magnitude, as the Python function does.
pub fn required_spacing_mil(differential_volts: f64) -> Option<f64> {
    let mut volts = differential_volts;
    if volts < 0.0 {
        volts = -volts;
    }
    for (_, high, spacing) in VOLTAGE_SPACING_MIL {
        if volts <= high {
            return Some(spacing);
        }
    }
    if volts > SPACING_TABLE_MAX_V {
        return None;
    }
    let last = VOLTAGE_SPACING_MIL[VOLTAGE_SPACING_MIL.len() - 1];
    let extra_mm = (volts - last.1) * SPACING_ABOVE_MAX_BAND_MM_PER_V;
    Some(last.2 + extra_mm / MM_PER_MIL)
}

// ---------------------------------------------------------------------------
// the batch projection
// ---------------------------------------------------------------------------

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

/// One required JSON number field of a query; a boolean is not a number.
fn math_number(query: &Map<String, Value>, key: &str, where_: &str) -> Result<f64> {
    let value = query
        .get(key)
        .ok_or_else(|| shape(format!("{where_} is missing the required field {key:?}")))?;
    // `Value::Bool(..).as_f64()` is `None`, so the type check is the parse; an
    // integer literal beyond f64 (`1e999`, or digits that overflow) parses to a
    // non-finite float and is refused here for the same reason Python's strict
    // loader refuses it.
    match value.as_f64() {
        Some(number) if number.is_finite() => Ok(number),
        // `1e999` keeps its literal (the crate reads numbers with
        // `arbitrary_precision`) but has no finite value; Python's strict loader
        // refuses it at the same place.
        _ if value.is_number() => Err(shape(format!(
            "{where_}.{key} must be a finite number, got {}",
            canonical_hint(value)
        ))),
        _ => Err(shape(format!(
            "{where_}.{key} must be a JSON number, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))),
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

/// One query's answer, or the refusal that names what is wrong with it.
fn project_query(query: &Value, index: usize, seen: &mut Vec<String>) -> Result<Value> {
    let where_ = format!("review-math-sample queries[{index}]");
    let fields = query.as_object().ok_or_else(|| {
        shape(format!(
            "{where_} is a JSON object, got {}",
            type_name(query)
        ))
    })?;
    let query_id = fields
        .get("queryId")
        .and_then(Value::as_str)
        .filter(|text| !text.is_empty())
        .ok_or_else(|| shape(format!("{where_} states a non-empty string queryId")))?
        .to_owned();
    if seen.contains(&query_id) {
        // Case-sensitive and unique: two answers filed under one id would make
        // the results array impossible to read back per query.
        return Err(shape(format!(
            "{where_}.queryId {query_id:?} repeats an earlier queryId in this batch; \
             queryId is case-sensitive and must be unique"
        )));
    }
    seen.push(query_id.clone());

    let operation = fields
        .get("operation")
        .and_then(Value::as_str)
        .unwrap_or("");
    let allowed: &[&str] = match operation {
        WIDTH_OPERATION => &WIDTH_QUERY_FIELDS,
        SPACING_OPERATION => &SPACING_QUERY_FIELDS,
        unknown => {
            return Err(shape(format!(
                "{where_}.operation is not one of [{WIDTH_OPERATION:?}, \
                 {SPACING_OPERATION:?}], got {}",
                serde_json::to_string(&json!(unknown)).unwrap_or_default()
            )));
        }
    };
    let mut unrelated: Vec<&str> = fields
        .keys()
        .map(String::as_str)
        .filter(|key| !allowed.contains(key))
        .collect();
    unrelated.sort_unstable();
    if !unrelated.is_empty() {
        return Err(shape(format!(
            "{where_} states field(s) {unrelated:?} that operation {operation:?} does not \
             take (it takes {allowed:?})"
        )));
    }

    let (value, display): (Value, Value) = if operation == WIDTH_OPERATION {
        let amps = math_number(fields, "amps", &where_)?;
        let inner = match fields.get("inner") {
            None => false,
            Some(Value::Bool(flag)) => *flag,
            Some(other) => {
                return Err(shape(format!(
                    "{where_}.inner must be a JSON boolean, got {} ({})",
                    canonical_hint(other),
                    type_name(other)
                )));
            }
        };
        let thickness = if fields.contains_key("thicknessMil") {
            math_number(fields, "thicknessMil", &where_)?
        } else {
            COPPER_THICKNESS_MIL
        };
        if thickness <= 0.0 {
            return Err(shape(format!(
                "{where_}.thicknessMil must be greater than 0, got {thickness:?}"
            )));
        }
        let width = required_width_mil(amps, inner, thickness);
        if !width.is_finite() {
            // Python raises `OverflowError` on the same expression; both sides
            // refuse rather than write an `Infinity` token into a contract.
            return Err(shape(format!(
                "{where_}.amps {amps:?} overflows the IPC-2221 relation"
            )));
        }
        (json!(width), json!(format!("{width:.1}")))
    } else {
        let volts = math_number(fields, "differentialVolts", &where_)?;
        match required_spacing_mil(volts) {
            Some(spacing) => (json!(spacing), json!(format!("{spacing:.1}"))),
            None => (Value::Null, Value::Null),
        }
    };

    Ok(json!({
        "queryId": query_id,
        "operation": operation,
        "value": value,
        "displayMil": display,
    }))
}

/// Project one declared batch (`boardwise.review-math-sample/1`) to its results
/// (`boardwise.review-math/1`): one row per query, in the order stated.
pub fn project_batch(payload: &Value) -> Result<Value> {
    let root = payload
        .as_object()
        .ok_or_else(|| shape("a review-math-sample is a JSON object"))?;
    for key in root.keys() {
        if !["schema", "name", "queries"].contains(&key.as_str()) {
            return Err(shape(format!(
                "a review-math-sample states schema/name/queries only, got an extra {key:?}"
            )));
        }
    }
    match root.get("schema") {
        Some(Value::String(tag)) if tag == REVIEW_MATH_SAMPLE_SCHEMA => {}
        other => {
            return Err(shape(format!(
                "unsupported review-math-sample schema: {}",
                other
                    .map(canonical_hint)
                    .unwrap_or_else(|| "missing".to_owned())
            )));
        }
    }
    if root
        .get("name")
        .and_then(Value::as_str)
        .filter(|text| !text.is_empty())
        .is_none()
    {
        return Err(shape("a review-math-sample states a non-empty name"));
    }
    let queries = root
        .get("queries")
        .and_then(Value::as_array)
        .ok_or_else(|| shape("a review-math-sample states a queries array"))?;

    let mut seen: Vec<String> = Vec::with_capacity(queries.len());
    let mut results = Vec::with_capacity(queries.len());
    for (index, query) in queries.iter().enumerate() {
        results.push(project_query(query, index, &mut seen)?);
    }
    Ok(json!({
        "schema": REVIEW_MATH_SCHEMA,
        "results": results,
    }))
}

/// Refuse any number in a `review-math` document that has no finite `f64` value.
///
/// The walk itself is [`require_finite_at`], shared with `review-geometry`: both
/// surfaces read numbers through typed accessors that already refuse a
/// non-finite one in a field they read, and this document-level walk is the
/// statement of the same rule for fields no accessor has read yet.
fn require_finite(value: &Value, path: &str) -> Result<()> {
    require_finite_at(value, path, "review-math")
}

/// The same walk, naming the surface that refused (`review-math`,
/// `review-geometry`).
pub(crate) fn require_finite_at(value: &Value, path: &str, surface: &str) -> Result<()> {
    match value {
        Value::Number(_) => match value.as_f64() {
            Some(number) if number.is_finite() => Ok(()),
            _ => Err(shape(format!(
                "{surface} input states a non-finite number at {path}: {}",
                canonical_hint(value)
            ))),
        },
        Value::Array(items) => {
            for (index, item) in items.iter().enumerate() {
                require_finite_at(item, &format!("{path}[{index}]"), surface)?;
            }
            Ok(())
        }
        Value::Object(fields) => {
            for (key, item) in fields {
                require_finite_at(item, &format!("{path}.{key}"), surface)?;
            }
            Ok(())
        }
        _ => Ok(()),
    }
}

/// Project one **stdin batch** with no schema file, case book or repository
/// root: the production entry point (621B).
///
/// `input` is the raw body the command read, capped at
/// [`REVIEW_MATH_INPUT_LIMIT_BYTES`] bytes **and** [`REVIEW_MATH_QUERY_LIMIT`]
/// queries, so an oversized body or an over-long batch is refused by name
/// rather than parsed or truncated. Everything after the parse is
/// [`project_batch`] — the same root and query whitelists, the same defaults, id
/// uniqueness, arithmetic and display rounding the differential arm uses — so
/// the two entry points cannot answer differently. Only the *document-level*
/// schema gate differs, and this one has none on purpose: it must not read
/// `contracts/json`, because a production process is not promised a checkout,
/// and a sentinel file cannot be allowed to decide what an arithmetic question
/// means.
pub fn project_json(input: &[u8]) -> Result<Value> {
    if input.len() > REVIEW_MATH_INPUT_LIMIT_BYTES {
        return Err(shape(format!(
            "review-math input is {} bytes, over the {} byte limit",
            input.len(),
            REVIEW_MATH_INPUT_LIMIT_BYTES
        )));
    }
    let payload: Value = serde_json::from_slice(input)?;
    require_finite(&payload, "$")?;
    // The query cap is this layer's own and is checked before the projection, so
    // no work is done for a batch that may not be answered at all. A root whose
    // `queries` is missing or is not an array is left to `project_batch`: those
    // refusals already name the field, and pre-empting them here would only
    // restate them less precisely.
    if let Some(count) = payload
        .get("queries")
        .and_then(Value::as_array)
        .map(Vec::len)
        .filter(|count| *count > REVIEW_MATH_QUERY_LIMIT)
    {
        return Err(shape(format!(
            "review-math input states {count} queries, over the {} query limit",
            REVIEW_MATH_QUERY_LIMIT
        )));
    }
    project_batch(&payload)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The contract's own worked example (§3): 3 A external, 1 oz copper. The
    /// docstring's internal figure is the **display** rounding of this value.
    const THREE_AMP_EXTERNAL: f64 = 53.81831752806748;

    /// The inner conductor of the same current: `k` is exactly half, so the area
    /// scales by `2^(1/0.725)` and the width with it.
    fn three_amp_internal() -> f64 {
        THREE_AMP_EXTERNAL * 2f64.powf(1.0 / CURRENT_EXPONENT_AREA)
    }

    fn batch(queries: Value) -> Value {
        json!({
            "schema": REVIEW_MATH_SAMPLE_SCHEMA,
            "name": "synthetic IPC arithmetic",
            "queries": queries,
        })
    }

    fn results(payload: &Value) -> Vec<Value> {
        project_batch(payload)
            .expect("the batch validates")
            .get("results")
            .and_then(Value::as_array)
            .cloned()
            .expect("results is an array")
    }

    fn refusal(payload: &Value) -> String {
        project_batch(payload)
            .expect_err("the batch is refused")
            .to_string()
    }

    fn value_of(row: &Value) -> f64 {
        row.get("value")
            .and_then(Value::as_f64)
            .expect("value is a number")
    }

    #[test]
    fn width_matches_the_contracts_worked_examples() {
        // 1e-9 is the differential's own tolerance and still pins the constant:
        // reading `INNER_K` for an outer conductor doubles the answer.
        assert!(
            (required_width_mil(3.0, false, COPPER_THICKNESS_MIL) - THREE_AMP_EXTERNAL).abs()
                <= 1e-9
        );
        assert!(
            (required_width_mil(3.0, true, COPPER_THICKNESS_MIL) - three_amp_internal()).abs()
                <= 1e-9
        );
        // The internal answer is the one a reader sees as 140.0 mil.
        assert_eq!(format!("{:.1}", three_amp_internal()), "140.0");
        // A non-positive current has nothing to carry.
        assert_eq!(required_width_mil(0.0, false, COPPER_THICKNESS_MIL), 0.0);
        assert_eq!(required_width_mil(-2.5, true, COPPER_THICKNESS_MIL), 0.0);
        // Thickness divides the area: half the copper, twice the width.
        let thin = required_width_mil(3.0, false, COPPER_THICKNESS_MIL / 2.0);
        assert!((thin - 2.0 * required_width_mil(3.0, false, COPPER_THICKNESS_MIL)).abs() <= 1e-9);
    }

    #[test]
    fn spacing_walks_the_table_and_stops_at_the_ceiling() {
        // Each band's own high edge answers that band (`<= high`).
        assert_eq!(required_spacing_mil(0.0), Some(4.0));
        assert_eq!(required_spacing_mil(15.0), Some(4.0));
        assert_eq!(required_spacing_mil(30.0), Some(4.0));
        assert_eq!(required_spacing_mil(150.0), Some(24.0));
        assert_eq!(required_spacing_mil(300.0), Some(50.0));
        assert_eq!(required_spacing_mil(500.0), Some(100.0));
        // …and the far side of each edge answers the next one.
        assert_eq!(required_spacing_mil(15.5), Some(4.0));
        assert_eq!(required_spacing_mil(30.5), Some(24.0));
        assert_eq!(required_spacing_mil(150.5), Some(50.0));
        assert_eq!(required_spacing_mil(300.5), Some(100.0));
        // Above the last band the standard continues arithmetically: 501 V is
        // 100 mil + 1 V × 0.005 mm.
        let above = required_spacing_mil(501.0).expect("501 V is still the table's");
        assert!((above - (100.0 + 0.005 / MM_PER_MIL)).abs() <= 1e-12);
        // 1000 V is the last answer, 1000 V + ε is not answered at all.
        let ceiling = required_spacing_mil(1000.0).expect("1000 V is the table's own ceiling");
        assert!((ceiling - (100.0 + 500.0 * 0.005 / MM_PER_MIL)).abs() <= 1e-12);
        assert_eq!(required_spacing_mil(1000.5), None);
        assert_eq!(required_spacing_mil(1e9), None);
        // A negative difference is read as its magnitude.
        assert_eq!(required_spacing_mil(-500.0), Some(100.0));
        assert_eq!(required_spacing_mil(-0.0), Some(4.0));
    }

    #[test]
    fn a_batch_projects_one_ordered_row_per_query() {
        let payload = batch(json!([
            {"queryId": "w1", "operation": WIDTH_OPERATION, "amps": 3.0},
            {"queryId": "s1", "operation": SPACING_OPERATION, "differentialVolts": 500.0},
            {"queryId": "W1", "operation": WIDTH_OPERATION, "amps": 1.0},
        ]));
        let projected = project_batch(&payload).expect("the batch validates");
        assert_eq!(projected["schema"], REVIEW_MATH_SCHEMA);
        let rows = results(&payload);
        assert_eq!(rows.len(), 3);
        // Order is the input's, and `queryId` is case-sensitive: `W1` is a
        // second id, not a repeat of `w1`.
        let ids: Vec<&str> = rows
            .iter()
            .map(|row| row["queryId"].as_str().expect("queryId"))
            .collect();
        assert_eq!(ids, ["w1", "s1", "W1"]);
        assert_eq!(rows[0]["operation"], WIDTH_OPERATION);
        assert_eq!(rows[1]["operation"], SPACING_OPERATION);
        assert_eq!(rows[1]["displayMil"], "100.0");
        assert_eq!(rows[0]["displayMil"], "53.8");
        assert!((value_of(&rows[0]) - THREE_AMP_EXTERNAL).abs() <= 1e-9);
    }

    #[test]
    fn an_empty_batch_projects_an_empty_results_array() {
        let projected = project_batch(&batch(json!([]))).expect("an empty batch is legal");
        assert_eq!(
            projected,
            json!({"schema": REVIEW_MATH_SCHEMA, "results": []})
        );
    }

    #[test]
    fn the_defaults_are_the_functions_defaults() {
        let bare = results(&batch(json!([
            {"queryId": "w", "operation": WIDTH_OPERATION, "amps": 3.0},
        ])));
        let explicit = results(&batch(json!([
            {
                "queryId": "w",
                "operation": WIDTH_OPERATION,
                "amps": 3.0,
                "inner": false,
                "thicknessMil": 1.378,
            },
        ])));
        assert_eq!(bare[0]["value"], explicit[0]["value"]);
        // And the default is the outer conductor's constant, not the inner one.
        assert!((value_of(&bare[0]) - THREE_AMP_EXTERNAL).abs() <= 1e-9);
        let inner = results(&batch(json!([
            {"queryId": "w", "operation": WIDTH_OPERATION, "amps": 3.0, "inner": true},
        ])));
        assert!((value_of(&inner[0]) - three_amp_internal()).abs() <= 1e-9);
        assert_eq!(inner[0]["displayMil"], "140.0");
    }

    #[test]
    fn a_null_value_carries_a_null_display() {
        let rows = results(&batch(json!([
            {"queryId": "s", "operation": SPACING_OPERATION, "differentialVolts": 1001.0},
        ])));
        assert_eq!(rows[0]["value"], Value::Null);
        assert_eq!(rows[0]["displayMil"], Value::Null);
    }

    #[test]
    fn a_positive_answer_below_one_tenth_displays_as_zero() {
        let rows = results(&batch(json!([
            {"queryId": "w", "operation": WIDTH_OPERATION, "amps": 1e-9},
        ])));
        assert!(value_of(&rows[0]) > 0.0);
        assert_eq!(rows[0]["displayMil"], "0.0");
    }

    #[test]
    fn refusals_name_the_field_they_are_about() {
        // A missing required number.
        let message = refusal(&batch(
            json!([{"queryId": "w", "operation": WIDTH_OPERATION}]),
        ));
        assert!(message.contains("amps"), "{message}");
        // A boolean where a number belongs.
        let message = refusal(&batch(json!([
            {"queryId": "w", "operation": WIDTH_OPERATION, "amps": true},
        ])));
        assert!(message.contains("JSON number"), "{message}");
        assert!(message.contains("boolean"), "{message}");
        // The other operation's field.
        let message = refusal(&batch(json!([
            {
                "queryId": "w",
                "operation": WIDTH_OPERATION,
                "amps": 1.0,
                "differentialVolts": 5.0,
            },
        ])));
        assert!(message.contains("differentialVolts"), "{message}");
        // An unknown operation.
        let message = refusal(&batch(json!([
            {"queryId": "x", "operation": "required_witdh_mil", "amps": 1.0},
        ])));
        assert!(message.contains("required_spacing_mil"), "{message}");
        // A repeated id is case-sensitive, so this is the same id twice.
        let message = refusal(&batch(json!([
            {"queryId": "w", "operation": WIDTH_OPERATION, "amps": 1.0},
            {"queryId": "w", "operation": WIDTH_OPERATION, "amps": 2.0},
        ])));
        assert!(message.contains("repeats an earlier queryId"), "{message}");
        // A non-positive copper thickness — `0` and `-1` both.
        for thickness in [json!(0), json!(-1.5)] {
            let message = refusal(&batch(json!([{
                "queryId": "w",
                "operation": WIDTH_OPERATION,
                "amps": 1.0,
                "thicknessMil": thickness,
            }])));
            assert!(message.contains("greater than 0"), "{message}");
        }
        // An explicit `inner` that is not a boolean.
        let message = refusal(&batch(json!([{
            "queryId": "w",
            "operation": WIDTH_OPERATION,
            "amps": 1.0,
            "inner": 0,
        }])));
        assert!(message.contains("JSON boolean"), "{message}");
        // A non-finite literal, and a query that is not an object.
        let overflowing: Value = serde_json::from_str(
            r#"{"schema":"boardwise.review-math-sample/1","name":"n","queries":[
                 {"queryId":"w","operation":"required_width_mil","amps":1e999}]}"#,
        )
        .expect("1e999 parses to a number");
        let message = refusal(&overflowing);
        assert!(message.contains("finite"), "{message}");
        let message = refusal(&batch(json!([42])));
        assert!(message.contains("JSON object"), "{message}");
    }

    #[test]
    fn the_batch_root_states_three_fields_and_no_more() {
        let message = refusal(&json!({
            "schema": REVIEW_MATH_SAMPLE_SCHEMA,
            "name": "n",
            "queries": [],
            "extra": 1,
        }));
        assert!(message.contains("extra"), "{message}");
        let message = refusal(&json!({
            "schema": REVIEW_MATH_SAMPLE_SCHEMA,
            "queries": [],
        }));
        assert!(message.contains("non-empty name"), "{message}");
        let message = refusal(&json!({"schema": REVIEW_MATH_SAMPLE_SCHEMA, "name": "n"}));
        assert!(message.contains("queries array"), "{message}");
        let message = refusal(&json!({
            "schema": "boardwise.review-math-sample/2",
            "name": "n",
            "queries": [],
        }));
        assert!(
            message.contains("unsupported review-math-sample schema"),
            "{message}"
        );
    }

    /// The exact bytes a production caller writes for one width query: the
    /// entry point is defined on bytes, so this test owns the bytes.
    fn stdin_batch(queries: &str) -> String {
        format!(
            r#"{{"schema":"{REVIEW_MATH_SAMPLE_SCHEMA}","name":"pcb-track-ampacity","queries":[{queries}]}}"#
        )
    }

    #[test]
    fn project_json_answers_the_same_as_project_batch() {
        let text = stdin_batch(
            r#"{"queryId":"w0-outer","operation":"required_width_mil","amps":3.0,"inner":false,"thicknessMil":1.378}"#,
        );
        let projected = project_json(text.as_bytes()).expect("the batch validates");
        let parsed: Value = serde_json::from_str(&text).expect("the batch parses");
        assert_eq!(
            projected,
            project_batch(&parsed).expect("the batch validates")
        );
        assert_eq!(projected["schema"], REVIEW_MATH_SCHEMA);
        assert_eq!(projected["results"][0]["queryId"], "w0-outer");
        assert_eq!(projected["results"][0]["displayMil"], "53.8");
        assert!((value_of(&projected["results"][0]) - THREE_AMP_EXTERNAL).abs() <= 1e-9);
    }

    #[test]
    fn project_json_refuses_an_over_limit_body_without_parsing_it() {
        // A *valid* document padded with legal trailing whitespace past the
        // ceiling: the refusal can only come from the byte limit, because the
        // parser would have accepted these exact bytes.
        let mut text = stdin_batch("");
        text.push_str(&" ".repeat(REVIEW_MATH_INPUT_LIMIT_BYTES + 1 - text.len()));
        let message = project_json(text.as_bytes())
            .expect_err("the body is over the limit")
            .to_string();
        assert!(
            message.contains(&REVIEW_MATH_INPUT_LIMIT_BYTES.to_string()),
            "{message}"
        );
        assert!(message.contains("limit"), "{message}");
        // Exactly at the ceiling is still read.
        let mut text = stdin_batch("");
        text.push_str(&" ".repeat(REVIEW_MATH_INPUT_LIMIT_BYTES - text.len()));
        assert_eq!(text.len(), REVIEW_MATH_INPUT_LIMIT_BYTES);
        project_json(text.as_bytes()).expect("a body at the ceiling is read");
    }

    #[test]
    fn project_json_refuses_bad_json_and_non_finite_numbers() {
        let message = project_json(b"{").expect_err("truncated JSON").to_string();
        assert!(message.contains("JSON"), "{message}");
        let text = stdin_batch(r#"{"queryId":"w","operation":"required_width_mil","amps":1e999}"#);
        let message = project_json(text.as_bytes())
            .expect_err("1e999 has no finite value")
            .to_string();
        assert!(message.contains("non-finite"), "{message}");
        // And the same refusal for a non-finite number outside any query field.
        let text =
            r#"{"schema":"boardwise.review-math-sample/1","name":"n","queries":[],"x":1e999}"#;
        let message = project_json(text.as_bytes())
            .expect_err("a non-finite number anywhere is refused")
            .to_string();
        assert!(message.contains("non-finite"), "{message}");
        // The semantic refusals are `project_batch`'s, unchanged.
        let text = stdin_batch(r#"{"queryId":"w","operation":"required_witdh_mil","amps":1.0}"#);
        let message = project_json(text.as_bytes())
            .expect_err("an unknown operation is refused")
            .to_string();
        assert!(message.contains("required_spacing_mil"), "{message}");
    }

    #[test]
    fn project_json_answers_null_and_an_empty_batch() {
        let text = stdin_batch(
            r#"{"queryId":"s","operation":"required_spacing_mil","differentialVolts":1001.0}"#,
        );
        let projected = project_json(text.as_bytes()).expect("the batch validates");
        assert_eq!(projected["results"][0]["value"], Value::Null);
        assert_eq!(projected["results"][0]["displayMil"], Value::Null);
        let projected = project_json(stdin_batch("").as_bytes()).expect("an empty batch is legal");
        assert_eq!(projected["results"], json!([]));
    }

    /// Minimal width queries, one id each: the smallest query the contract
    /// takes, so the count test below cannot be a byte test in disguise.
    fn query_batch(count: usize) -> String {
        let queries: Vec<String> = (0..count)
            .map(|index| {
                format!(r#"{{"queryId":"q{index}","operation":"required_width_mil","amps":1.0}}"#)
            })
            .collect();
        stdin_batch(&queries.join(","))
    }

    #[test]
    fn the_query_cap_answers_4096_and_refuses_4097_by_name() {
        let body = query_batch(REVIEW_MATH_QUERY_LIMIT);
        assert!(
            body.len() < REVIEW_MATH_INPUT_LIMIT_BYTES / 4,
            "the count, not the byte ceiling, is what this test pins: {} bytes",
            body.len()
        );
        let projected = project_json(body.as_bytes()).expect("4096 queries are answered whole");
        assert_eq!(
            projected["results"].as_array().expect("results").len(),
            REVIEW_MATH_QUERY_LIMIT
        );
        let message = project_json(query_batch(REVIEW_MATH_QUERY_LIMIT + 1).as_bytes())
            .expect_err("4097 queries are refused")
            .to_string();
        assert!(
            message.contains(&(REVIEW_MATH_QUERY_LIMIT + 1).to_string()),
            "{message}"
        );
        assert!(
            message.contains(&REVIEW_MATH_QUERY_LIMIT.to_string()),
            "{message}"
        );
        // A root whose `queries` is missing keeps `project_batch`'s own refusal:
        // the cap never states that one for it.
        let message = project_json(br#"{"schema":"boardwise.review-math-sample/1","name":"n"}"#)
            .expect_err("a root without queries is refused")
            .to_string();
        assert!(message.contains("queries array"), "{message}");
    }
}
