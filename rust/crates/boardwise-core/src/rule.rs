//! The review-rule surface — 621D7, the Rust half of `pcb-voltage-spacing`.
//!
//! `VoltageSpacing.check` under `require` used to spend **two batches of
//! processes** on one board: a geometry batch (four clearance variants per net
//! pair) and a review-math batch (the required spacing per judged voltage), with
//! Python deciding afterwards what each pair's numbers meant. This module answers
//! the whole rule for one board in **one** process: given the board's shapes, the
//! four clearance queries per net pair, the priced nets and the pairs themselves,
//! it measures each pair through [`crate::geometry::best_pair`], judges it through
//! [`crate::review_math::required_spacing_mil`] and states one complete verdict
//! per pair. Neither measurement nor threshold is re-implemented here: this is the
//! assembly of the two, and nothing else.
//!
//! What stays in Python is everything that needs more than a board file: the
//! priced voltage table (`rails` + the architecture enum + the ground predicate),
//! the UNKNOWN-volts rows, and the Finding text, identity, ordering, report and
//! exit code. `nets[].isGround` arrives already decided, because the net-name
//! predicate is intent, not geometry — this surface only reads it.
//!
//! Three things carry the contract (§2 and §3 of
//! `tasks/621d7_voltage_spacing_rule.md`):
//!
//! 1. **The judgement order is the contract.** Same-potential exemption (two
//!    clauses, no measurement needed for the first) → unmeasurable → band lookup
//!    → margin → shortfall with its pitch/severity mapping. Reordering two of
//!    those exits changes which pairs are silent on a real board, so [`judge`]
//!    follows the Python sequence line for line instead of "cleaning it up".
//! 2. **A reading is read back, never recomputed.** `overlapping` is
//!    `shared layer ∧ distance == 0.0` and `within_one_footprint` is 「a
//!    component on both sides, the same one」 — both read off the [`Measured`]
//!    pair this module already selected, because the row's `distance` *is* that
//!    pair's capsule gap. Re-measuring the pair to ask whether it overlaps would
//!    be a second fact source for one answer.
//! 3. **The four clearance queries are stated, not implied.** `pairs[]` names
//!    `sameLayer`/`sameLayerIgnore`/`planView`/`planViewIgnore` explicitly; the
//!    same-layer row is read first and the plan-view row is adopted **only** when
//!    it shares a layer (127b: a pair whose closest copper is a prepreg apart is
//!    not judged). Each row's own `sameLayerOnly`/`ignoreWithinComponent` flags
//!    are the filters it is measured with, exactly as a `review-geometry`
//!    clearance states them.
//!
//! The document is `boardwise.review-rule/1`, closed at every level and dispatched
//! on `name` (`pcb-voltage-spacing` is the only rule this batch answers; an
//! unknown name is refused by name rather than defaulted). The projection is the
//! same tag with `pairs` in request order, one row per pair:
//!
//! ```json
//! {"queryId":"p0","verdict":"shortfall","severity":"WARN","sameNominal":false,
//!  "judgedVolts":24.0,"requiredMil":4.0,
//!  "measured":{"a":12,"b":307,"distance":5.9843},
//!  "pitch":false,"external":{"a":null,"b":null,"distance":null}}
//! ```
//!
//! `verdict` covers all five exits (`exempt_one_node`, `unmeasurable`,
//! `band_unknown`, `pass`, `shortfall`) so a silence row is pinnable too;
//! `severity` is stated only where there is something to report (`shortfall`
//! WARN/INFO, `band_unknown` INFO). `measured` is the selected reading and its
//! three fields are **all** `null` when no pair could be measured — the mixture
//! `measuremath` already refuses, made unrepresentable here by one constructor
//! ([`nearness`]). `external` is the `ignoreWithinComponent` reading and only
//! exists for a pitch row, which is the only row that has a reason to ask.
//!
//! `judgedVolts` and `requiredMil` follow the verdict (contract §3, 「数字字段按
//! verdict 出场」): a row carries only the numbers its exit used. `pass` and
//! `shortfall` state both, `band_unknown` states the voltage it could not look up
//! and no band (`requiredMil` is null exactly where the table does not answer,
//! above [`crate::review_math::SPACING_TABLE_MAX_V`]), and the two silence exits
//! — `exempt_one_node` and `unmeasurable` — state neither. The arithmetic still
//! runs for every pair (the swing bound is `max(|a|,|b|)` under `sameNominal` and
//! `|a-b|` otherwise); what changes is that a silence row no longer *claims* a
//! number no exit used, which is what lets the Python side refuse one that
//! arrives with a number on it.
//!
//! Every ceiling is `geometry`'s own: [`RULE_INPUT_LIMIT_BYTES`] (64 MiB),
//! [`RULE_CLEARANCE_LIMIT`] and [`RULE_PAIR_LIMIT`] (4096 each) and
//! [`MAX_INTERNAL_PAIRS`] (16 000 000, refused before the first pair is
//! measured). A body or batch over the line is refused by name, never split,
//! truncated or partially answered.

use std::collections::HashMap;

use serde_json::{Map, Value, json};

use crate::geometry::{
    ClearanceQuery, Shape, best_pair, bool_field, canonical_hint, clearance_from_value,
    number_field, object, only_fields, query_id, shape_from_value, string_field, type_name,
};
use crate::review_math::required_spacing_mil;
use crate::{ContractError, Result};

/// Input tag **and** output tag of one review-rule document.
pub const RULE_SCHEMA: &str = "boardwise.review-rule/1";

/// The one rule this surface answers, named by the document's `name`.
pub const VOLTAGE_SPACING_RULE: &str = "pcb-voltage-spacing";

/// The largest body [`project_json`] will read: 64 MiB, `geometry`'s ceiling.
///
/// A **refusal**, never a truncation: a board's shape list is large, and a body
/// cut in half would be answered as if it were whole.
pub const RULE_INPUT_LIMIT_BYTES: usize = crate::geometry::GEOMETRY_INPUT_LIMIT_BYTES;

/// The most clearance queries one document may state: 4096.
///
/// Four variants per net pair, so this is the ceiling `check`'s 1024 priced net
/// pairs meet — and the ceiling `geometry` states for its own queries.
pub const RULE_CLEARANCE_LIMIT: usize = crate::geometry::GEOMETRY_QUERY_LIMIT;

/// The most net pairs one document may ask to judge: 4096.
///
/// One row per pair, so this is also the output row ceiling.
pub const RULE_PAIR_LIMIT: usize = crate::geometry::GEOMETRY_QUERY_LIMIT;

/// The most candidate pairs the stated clearance queries may measure:
/// 16 000 000, `geometry`'s own budget.
pub const MAX_INTERNAL_PAIRS: u128 = crate::geometry::MAX_INTERNAL_PAIRS;

/// `same_nominal`'s and `_same_potential`'s 「one potential」 tolerance (1e-9).
const SAME_POTENTIAL_EPSILON: f64 = 1e-9;

/// `measured.distance + 1e-9 >= needed` — the margin test's slack.
const MARGIN_EPSILON: f64 = 1e-9;

const ROOT_FIELDS: [&str; 6] = ["schema", "name", "shapes", "clearances", "nets", "pairs"];
const NET_FIELDS: [&str; 3] = ["net", "volts", "isGround"];
const PAIR_FIELDS: [&str; 7] = [
    "queryId",
    "netA",
    "netB",
    "sameLayer",
    "sameLayerIgnore",
    "planView",
    "planViewIgnore",
];

fn refuse(message: impl Into<String>) -> ContractError {
    ContractError::Shape(message.into())
}

// ---------------------------------------------------------------------------
// the verdict and severity vocabulary
// ---------------------------------------------------------------------------

/// The five exits one net pair can reach — `_one_pair`'s whole answer.
///
/// Closed on purpose: the row builder takes this enum, so an unknown verdict is
/// not something this surface can write. [`parse_verdict`] is the same closed
/// vocabulary read the other way, for a caller validating rows.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Verdict {
    /// Two ground nets, or one potential *and* geometrically coincident copper:
    /// one node, so spacing is not the question (§2.2).
    ExemptOneNode,
    /// No measurable pair: the pour blind spot or a cross-layer pair (§2.3).
    Unmeasurable,
    /// The table does not answer above 1000 V (§2.5): INFO, never a guess.
    BandUnknown,
    /// The measured gap meets the band (§2.6).
    Pass,
    /// The measured gap falls short: WARN, or INFO for a footprint pitch whose
    /// nearest pair outside that footprint passes (§2.7).
    Shortfall,
}

impl Verdict {
    /// Every verdict, in the order the judgement reaches them.
    pub const ALL: [Verdict; 5] = [
        Verdict::ExemptOneNode,
        Verdict::Unmeasurable,
        Verdict::BandUnknown,
        Verdict::Pass,
        Verdict::Shortfall,
    ];

    /// The word a row states, and the only words a row may state.
    pub fn word(self) -> &'static str {
        match self {
            Verdict::ExemptOneNode => "exempt_one_node",
            Verdict::Unmeasurable => "unmeasurable",
            Verdict::BandUnknown => "band_unknown",
            Verdict::Pass => "pass",
            Verdict::Shortfall => "shortfall",
        }
    }
}

/// One verdict word as the enum, or a refusal naming the vocabulary.
///
/// The Python half validates every row it reads against the same closed list; the
/// inverse lives here so the two languages cannot drift on a spelling without one
/// of them turning red.
pub fn parse_verdict(word: &str) -> Result<Verdict> {
    Verdict::ALL
        .into_iter()
        .find(|verdict| verdict.word() == word)
        .ok_or_else(|| {
            refuse(format!(
                "{word:?} is not a review-rule verdict; the vocabulary is \
                 exempt_one_node/unmeasurable/band_unknown/pass/shortfall"
            ))
        })
}

/// The severity a reported row carries — and only a reported row carries one.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Severity {
    Warn,
    Info,
}

impl Severity {
    pub fn word(self) -> &'static str {
        match self {
            Severity::Warn => "WARN",
            Severity::Info => "INFO",
        }
    }
}

// ---------------------------------------------------------------------------
// the document: nets and pairs
// ---------------------------------------------------------------------------

/// One net's price, as `nets[]` states it.
///
/// `is_ground` arrives already decided by the Python side's `is_ground_net`: a
/// net-name predicate is intent (`GND`/`PGND`/`AGND`… by the project's
/// convention), not something a board file answers, so this surface must not
/// guess at it.
#[derive(Clone, Copy, Debug)]
struct Net {
    volts: f64,
    is_ground: bool,
}

/// One net pair to judge, with its four clearance queries named.
#[derive(Clone, Debug)]
struct Pair {
    query_id: String,
    net_a: String,
    net_b: String,
    same_layer: String,
    same_layer_ignore: String,
    plan_view: String,
    plan_view_ignore: String,
}

fn list<'a>(root: &'a Map<String, Value>, key: &str) -> Result<&'a Vec<Value>> {
    match root.get(key) {
        Some(Value::Array(items)) => Ok(items),
        Some(other) => Err(refuse(format!(
            "a review-rule document states {key} as an array, got {} ({})",
            canonical_hint(other),
            type_name(other)
        ))),
        None => Err(refuse(format!(
            "a review-rule document states a {key} array"
        ))),
    }
}

fn net_from_value(value: &Value, index: usize, seen: &mut Vec<String>) -> Result<(String, Net)> {
    let where_ = format!("nets[{index}]");
    let fields = object(value, &where_)?;
    only_fields(fields, &NET_FIELDS, &where_)?;
    let name = string_field(fields, "net", &where_)?;
    if name.is_empty() {
        return Err(refuse(format!("{where_}.net must be a non-empty net name")));
    }
    if seen.contains(&name) {
        return Err(refuse(format!(
            "{where_}.net {name:?} repeats an earlier net; `nets` states one price per \
             net name, and a second statement of the same net cannot be honoured twice"
        )));
    }
    seen.push(name.clone());
    Ok((
        name,
        Net {
            volts: number_field(fields, "volts", &where_)?,
            is_ground: bool_field(fields, "isGround", &where_)?,
        },
    ))
}

fn pair_from_value(
    value: &Value,
    index: usize,
    seen: &mut Vec<String>,
    nets: &HashMap<String, Net>,
    clearances: &HashMap<&str, usize>,
) -> Result<Pair> {
    let where_ = format!("pairs[{index}]");
    let fields = object(value, &where_)?;
    only_fields(fields, &PAIR_FIELDS, &where_)?;
    let query_id = query_id(fields, &where_)?;
    if seen.contains(&query_id) {
        return Err(refuse(format!(
            "{where_}.queryId {query_id:?} repeats an earlier queryId in this document; \
             queryId is case-sensitive and must be unique"
        )));
    }
    seen.push(query_id.clone());
    let net_a = string_field(fields, "netA", &where_)?;
    let net_b = string_field(fields, "netB", &where_)?;
    if net_a == net_b {
        return Err(refuse(format!(
            "{where_} names net {net_a:?} on both sides; a pair is two different nets, \
             and one net against itself is not a spacing question"
        )));
    }
    for net in [&net_a, &net_b] {
        if !nets.contains_key(net) {
            return Err(refuse(format!(
                "{where_} names net {net:?}, which `nets` does not price"
            )));
        }
    }
    let same_layer = string_field(fields, "sameLayer", &where_)?;
    let same_layer_ignore = string_field(fields, "sameLayerIgnore", &where_)?;
    let plan_view = string_field(fields, "planView", &where_)?;
    let plan_view_ignore = string_field(fields, "planViewIgnore", &where_)?;
    for clearance in [
        &same_layer,
        &same_layer_ignore,
        &plan_view,
        &plan_view_ignore,
    ] {
        if !clearances.contains_key(clearance.as_str()) {
            return Err(refuse(format!(
                "{where_} names clearance {clearance:?}, which `clearances` does not state; \
                 all four variants of a pair are stated by the caller, never inferred"
            )));
        }
    }
    Ok(Pair {
        query_id,
        net_a,
        net_b,
        same_layer,
        same_layer_ignore,
        plan_view,
        plan_view_ignore,
    })
}

// ---------------------------------------------------------------------------
// the reading
// ---------------------------------------------------------------------------

/// One selected reading: the closest pair's document indices and its capsule gap,
/// plus the three facts `_clearance_result` reads back from that same pair.
///
/// Every field is read off the pair this document already chose. Nothing here is
/// a second measurement: `overlapping` is the readback's `shared layer ∧ distance
/// == 0.0`, and `within_one_footprint` is 「both elements name a component, the
/// same one」 — the `measuremath` spelling, which is why a track against a pad is
/// not a pitch.
#[derive(Clone, Copy, Debug)]
struct Measured {
    neighbor_a: usize,
    neighbor_b: usize,
    distance: f64,
    shares_a_layer: bool,
    overlapping: bool,
    within_one_footprint: bool,
}

/// One pair's judgement, in the shape the row needs.
#[derive(Clone, Copy, Debug)]
struct Judgement {
    verdict: Verdict,
    severity: Option<Severity>,
    same_nominal: bool,
    judged_volts: Option<f64>,
    required_mil: Option<f64>,
    measured: Option<Measured>,
    pitch: bool,
    external: Option<Measured>,
}

/// The reading one named clearance query states, or `None` when it has none.
///
/// The query's own `sameLayerOnly`/`ignoreWithinComponent` flags are the filters:
/// this surface selects *which* of the four stated variants to read, it does not
/// re-decide what a variant means.
fn read_query(
    shapes: &[Shape],
    clearances: &[ClearanceQuery],
    index: &HashMap<&str, usize>,
    pair: &Pair,
    clearance_id: &str,
) -> Result<Option<Measured>> {
    let position = *index.get(clearance_id).ok_or_else(|| {
        refuse(format!(
            "pair {:?} names clearance {clearance_id:?}, which this document does not state",
            pair.query_id
        ))
    })?;
    let query = &clearances[position];
    let found = best_pair(
        shapes,
        &query.a,
        &query.b,
        query.same_layer_only,
        query.ignore_within_component,
    )
    .map_err(|error| {
        refuse(format!(
            "pair {:?} asks for a measurement that does not exist: {error}",
            pair.query_id
        ))
    })?;
    let Some((distance, neighbor_a, neighbor_b)) = found else {
        return Ok(None);
    };
    let left = &shapes[neighbor_a];
    let right = &shapes[neighbor_b];
    let shares_a_layer = left.layers.iter().any(|layer| right.layers.contains(layer));
    Ok(Some(Measured {
        neighbor_a,
        neighbor_b,
        distance,
        shares_a_layer,
        // `distance == 0.0` is the row's own gap, which `_clearance_result`
        // reads back rather than re-measuring.
        overlapping: shares_a_layer && distance == 0.0,
        within_one_footprint: !left.component.is_empty() && left.component == right.component,
    }))
}

/// `_gap`: the same-layer reading, then the plan-view row **only** when it shares
/// a layer.
///
/// A plan-view projection that shares no layer is two bodies at least a prepreg
/// apart measured through each other — 127b's drop, which is why the fallback is
/// gated rather than taken.
fn gap(
    shapes: &[Shape],
    clearances: &[ClearanceQuery],
    index: &HashMap<&str, usize>,
    pair: &Pair,
    ignore_within_component: bool,
) -> Result<Option<Measured>> {
    let (same_layer, plan_view) = if ignore_within_component {
        (&pair.same_layer_ignore, &pair.plan_view_ignore)
    } else {
        (&pair.same_layer, &pair.plan_view)
    };
    if let Some(measured) = read_query(shapes, clearances, index, pair, same_layer)? {
        return Ok(Some(measured));
    }
    let Some(projected) = read_query(shapes, clearances, index, pair, plan_view)? else {
        return Ok(None);
    };
    Ok(projected.shares_a_layer.then_some(projected))
}

// ---------------------------------------------------------------------------
// the judgement
// ---------------------------------------------------------------------------

/// `_one_pair`'s decision, in `_one_pair`'s order (§2.1–§2.7).
///
/// The order is the contract, and two of its steps are easy to get subtly wrong:
///
/// * the double-ground exemption comes **before** the measurement test, because
///   two grounds are one node whether or not their copper could be measured;
/// * the second exemption clause needs the same-potential qualifier: two
///   *different*-voltage nets whose copper overlaps are a **short**, and 126c
///   pins `+5V` against `GND` at 0.0 mil as a WARN.
///
/// `judged` is the swing bound for a same-nominal pair and the difference
/// otherwise: what separates two conductors is the largest instantaneous
/// difference their own signals can present, not the difference of their
/// averages.
fn judge(
    shapes: &[Shape],
    clearances: &[ClearanceQuery],
    index: &HashMap<&str, usize>,
    pair: &Pair,
    nets: &HashMap<String, Net>,
) -> Result<Judgement> {
    let (volts_a, ground_a) = price(nets, pair, &pair.net_a)?;
    let (volts_b, ground_b) = price(nets, pair, &pair.net_b)?;
    let measured = gap(shapes, clearances, index, pair, false)?;
    let differential = (volts_a - volts_b).abs();
    let same_nominal = differential <= SAME_POTENTIAL_EPSILON;
    let judged = if same_nominal {
        volts_a.abs().max(volts_b.abs())
    } else {
        differential
    };
    let required_mil = required_spacing_mil(judged);
    // What a row carries is decided here, once: **a silence row carries no
    // numbers** (contract §3, 「数字字段按 verdict 出场」). The values are still
    // computed above — the judgement uses them — but `exempt_one_node` and
    // `unmeasurable` state neither, `band_unknown` states the voltage it could
    // not look up and no band, and only `pass`/`shortfall` state both. A row
    // therefore never claims a number no exit used, which is what lets the
    // Python side refuse a silence row that arrives with one.
    let exit = |verdict: Verdict, severity: Option<Severity>| {
        let judged_volts = match verdict {
            Verdict::ExemptOneNode | Verdict::Unmeasurable => None,
            _ => Some(judged),
        };
        let required_mil = match verdict {
            Verdict::Pass | Verdict::Shortfall => required_mil,
            _ => None,
        };
        Judgement {
            verdict,
            severity,
            same_nominal,
            judged_volts,
            required_mil,
            measured,
            pitch: false,
            external: None,
        }
    };
    if ground_a && ground_b {
        return Ok(exit(Verdict::ExemptOneNode, None));
    }
    if same_nominal && measured.is_some_and(|reading| reading.overlapping) {
        // `overlapping` already carries `distance == 0.0`, which is `<= 0.0`.
        return Ok(exit(Verdict::ExemptOneNode, None));
    }
    let Some(reading) = measured else {
        return Ok(exit(Verdict::Unmeasurable, None));
    };
    let Some(needed) = required_mil else {
        return Ok(exit(Verdict::BandUnknown, Some(Severity::Info)));
    };
    if reading.distance + MARGIN_EPSILON >= needed {
        return Ok(exit(Verdict::Pass, None));
    }
    let touching = reading.overlapping && reading.distance <= 0.0;
    let pitch = reading.within_one_footprint && !touching;
    let external = if pitch {
        gap(shapes, clearances, index, pair, true)?
    } else {
        None
    };
    let external_passes =
        external.is_some_and(|neighbor| neighbor.distance + MARGIN_EPSILON >= needed);
    let severity = if pitch && (external_passes || external.is_none()) {
        Severity::Info
    } else {
        Severity::Warn
    };
    Ok(Judgement {
        verdict: Verdict::Shortfall,
        severity: Some(severity),
        same_nominal,
        judged_volts: Some(judged),
        required_mil,
        measured,
        pitch,
        external,
    })
}

/// One net's price and ground flag, already validated at decode time.
fn price(nets: &HashMap<String, Net>, pair: &Pair, net: &str) -> Result<(f64, bool)> {
    let priced = nets.get(net).ok_or_else(|| {
        refuse(format!(
            "pair {:?} names net {net:?}, which `nets` does not price",
            pair.query_id
        ))
    })?;
    Ok((priced.volts, priced.is_ground))
}

// ---------------------------------------------------------------------------
// the rows
// ---------------------------------------------------------------------------

/// One reading as its row object: three fields, or three nulls.
///
/// The one constructor both `measured` and `external` go through, which is what
/// makes the mixed row (a null distance beside an index, or an index beside a
/// null distance) unrepresentable rather than merely refused.
fn nearness(measured: Option<Measured>) -> Value {
    match measured {
        Some(reading) => json!({
            "a": reading.neighbor_a,
            "b": reading.neighbor_b,
            "distance": reading.distance,
        }),
        None => json!({
            "a": Value::Null,
            "b": Value::Null,
            "distance": Value::Null,
        }),
    }
}

fn row(pair: &Pair, judgement: &Judgement) -> Value {
    json!({
        "queryId": pair.query_id.as_str(),
        "verdict": judgement.verdict.word(),
        "severity": judgement.severity.map(Severity::word),
        "sameNominal": judgement.same_nominal,
        "judgedVolts": judgement.judged_volts,
        "requiredMil": judgement.required_mil,
        "measured": nearness(judgement.measured),
        "pitch": judgement.pitch,
        "external": nearness(judgement.external),
    })
}

// ---------------------------------------------------------------------------
// the document
// ---------------------------------------------------------------------------

/// The candidate pairs the stated clearance queries ask to measure.
///
/// `pairs[]` costs no further measurement — each of its four lookups is one of
/// these queries — so the budget is `Σ len(a)·len(b)` over `clearances`, the same
/// sum `geometry` refuses.
fn candidate_pairs(clearances: &[ClearanceQuery]) -> u128 {
    let counts: Vec<(usize, usize)> = clearances
        .iter()
        .map(|query| (query.a.len(), query.b.len()))
        .collect();
    crate::geometry::internal_pair_budget(&counts, &[])
}

/// Project one `pcb-voltage-spacing` document (the body `name` dispatched to).
fn project_voltage_spacing(root: &Map<String, Value>) -> Result<Value> {
    only_fields(root, &ROOT_FIELDS, "a review-rule document")?;
    let shapes_value = list(root, "shapes")?;
    let clearances_value = list(root, "clearances")?;
    let nets_value = list(root, "nets")?;
    let pairs_value = list(root, "pairs")?;

    // Both ceilings first: no query is parsed and no shape is derived for a
    // document that may not be answered at all. Empty arrays are legal (an empty
    // answer), so these are ceilings and not floors.
    if clearances_value.len() > RULE_CLEARANCE_LIMIT {
        return Err(refuse(format!(
            "a review-rule document states {} clearance queries, over the \
             {RULE_CLEARANCE_LIMIT} clearance limit",
            clearances_value.len()
        )));
    }
    if pairs_value.len() > RULE_PAIR_LIMIT {
        return Err(refuse(format!(
            "a review-rule document states {} net pairs, over the {RULE_PAIR_LIMIT} \
             pair limit",
            pairs_value.len()
        )));
    }

    let mut shapes = Vec::with_capacity(shapes_value.len());
    for (index, value) in shapes_value.iter().enumerate() {
        shapes.push(shape_from_value(value, index)?);
    }

    let mut seen: Vec<String> = Vec::with_capacity(clearances_value.len());
    let mut clearances = Vec::with_capacity(clearances_value.len());
    for (index, value) in clearances_value.iter().enumerate() {
        clearances.push(clearance_from_value(value, index, shapes.len(), &mut seen)?);
    }
    let index_by_id: HashMap<&str, usize> = clearances
        .iter()
        .enumerate()
        .map(|(position, query)| (query.query_id.as_str(), position))
        .collect();

    let mut nets: HashMap<String, Net> = HashMap::with_capacity(nets_value.len());
    let mut seen_nets: Vec<String> = Vec::with_capacity(nets_value.len());
    for (position, value) in nets_value.iter().enumerate() {
        let (name, net) = net_from_value(value, position, &mut seen_nets)?;
        nets.insert(name, net);
    }

    let mut pairs = Vec::with_capacity(pairs_value.len());
    let mut seen_pairs: Vec<String> = Vec::with_capacity(pairs_value.len());
    for (position, value) in pairs_value.iter().enumerate() {
        pairs.push(pair_from_value(
            value,
            position,
            &mut seen_pairs,
            &nets,
            &index_by_id,
        )?);
    }

    // The candidate-pair budget, refused before the first pair is measured.
    let budget = candidate_pairs(&clearances);
    if budget > MAX_INTERNAL_PAIRS {
        return Err(refuse(format!(
            "a review-rule document asks to measure {budget} candidate pairs \
             (the clearance queries' len(a)·len(b)), over the {MAX_INTERNAL_PAIRS} \
             pair limit"
        )));
    }

    let mut rows = Vec::with_capacity(pairs.len());
    for pair in &pairs {
        rows.push(row(
            pair,
            &judge(&shapes, &clearances, &index_by_id, pair, &nets)?,
        ));
    }
    Ok(json!({
        "schema": RULE_SCHEMA,
        "name": VOLTAGE_SPACING_RULE,
        "pairs": rows,
    }))
}

/// Project one parsed `boardwise.review-rule/1` document.
///
/// The schema gate is the tag inside the body and the rule is the body's `name`:
/// a production process is not promised a checkout, so no sentinel file may
/// decide what a rule means. An unknown name is refused by name — this surface
/// does not have a default rule.
pub fn project_document(payload: &Value) -> Result<Value> {
    let root = object(payload, "a review-rule document")?;
    match root.get("schema") {
        Some(Value::String(tag)) if tag == RULE_SCHEMA => {}
        other => {
            return Err(refuse(format!(
                "unsupported review-rule schema: {}",
                other
                    .map(canonical_hint)
                    .unwrap_or_else(|| "missing".to_owned())
            )));
        }
    }
    let name = root
        .get("name")
        .and_then(Value::as_str)
        .filter(|text| !text.is_empty())
        .ok_or_else(|| refuse("a review-rule document states a non-empty name"))?;
    match name {
        VOLTAGE_SPACING_RULE => project_voltage_spacing(root),
        other => Err(refuse(format!(
            "unknown rule name {other:?}; this surface answers {VOLTAGE_SPACING_RULE} \
             only and does not fall back to a default rule"
        ))),
    }
}

/// Project one **stdin document** with no schema file, case book or repository
/// root: the production entry point.
///
/// `input` is the raw body the command read, capped at [`RULE_INPUT_LIMIT_BYTES`]
/// so an oversized body is refused by name rather than parsed or truncated.
/// Everything after the parse is [`project_document`], so the two entry points
/// cannot answer differently.
pub fn project_json(input: &[u8]) -> Result<Value> {
    if input.len() > RULE_INPUT_LIMIT_BYTES {
        return Err(refuse(format!(
            "review-rule input is {} bytes, over the {RULE_INPUT_LIMIT_BYTES} byte limit",
            input.len()
        )));
    }
    let payload: Value = serde_json::from_slice(input)?;
    crate::review_math::require_finite_at(&payload, "$", "review-rule")?;
    project_document(&payload)
}
