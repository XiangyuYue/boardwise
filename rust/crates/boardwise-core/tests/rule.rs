//! The `pcb-voltage-spacing` rule surface (621D7): records, judgement, homology.
//!
//! Three groups of assertions, each about a different promise:
//!
//! 1. **The record contract** — a closed root, `queryId` uniqueness, one price
//!    per net, four stated clearance queries per pair, finite numbers, and the
//!    ceilings refused before any pair is measured. Every refusal names the field
//!    it is about.
//! 2. **The five exits** (§2 of `tasks/621d7_voltage_spacing_rule.md`) — each
//!    judged from synthetic shapes: the double-ground and coincident-copper
//!    exemptions, the cross-layer drop, the band above 1000 V, the margin, the
//!    swing bound on a same-nominal pair, touching copper, and the three ways a
//!    footprint pitch can come back (INFO/PASS-outside, WARN-outside, INFO with
//!    no outside pair at all).
//! 3. **Homology** — the row's `distance` is `geometry::best_pair`'s answer for
//!    the same document, and its `requiredMil` is
//!    `review_math::required_spacing_mil`'s. A second, slightly different
//!    measurement or threshold hiding in this module would turn these red while
//!    every other assertion stayed green.

use boardwise_core::geometry::{Point, Shape, best_pair};
use boardwise_core::review_math::required_spacing_mil;
use boardwise_core::rule::{self, Severity, Verdict};
use serde_json::{Value, json};
use std::collections::HashSet;

// -- the document vocabulary -----------------------------------------------
//
// Every probe document is built from these four builders, so a test states the
// shapes, the two index lists, the two prices and nothing else. A pair's four
// clearance queries are always the same four variants, which is what `check`
// asks for: (sameLayerOnly, ignoreWithinComponent) = (T,F) (T,T) (F,F) (F,T).

fn disc(radius: f64, layer: i64, component: &str, x: f64, y: f64) -> String {
    format!(
        r#"{{"radius":{radius},"layers":[{layer}],"component":"{component}","isPour":false,
             "rings":[[[{x},{y}]]]}}"#
    )
}

fn clearances(id: &str, a: &[usize], b: &[usize]) -> String {
    let a = format!("{a:?}");
    let b = format!("{b:?}");
    [
        ("sl", true, false),
        ("sli", true, true),
        ("pv", false, false),
        ("pvi", false, true),
    ]
    .iter()
    .map(|(suffix, same_layer_only, ignore)| {
        format!(
            r#"{{"queryId":"{id}{suffix}","a":{a},"b":{b},
                 "sameLayerOnly":{same_layer_only},
                 "ignoreWithinComponent":{ignore}}}"#
        )
    })
    .collect::<Vec<_>>()
    .join(",")
}

fn net(name: &str, volts: f64, is_ground: bool) -> String {
    format!(r#"{{"net":"{name}","volts":{volts},"isGround":{is_ground}}}"#)
}

fn pair(id: &str, net_a: &str, net_b: &str) -> String {
    pair_with(id, net_a, net_b, id)
}

/// The same, naming one clearance quadruple by a different id — many pairs may
/// share one quadruple.
fn pair_with(id: &str, net_a: &str, net_b: &str, clearances_id: &str) -> String {
    format!(
        r#"{{"queryId":"{id}","netA":"{net_a}","netB":"{net_b}",
             "sameLayer":"{clearances_id}sl","sameLayerIgnore":"{clearances_id}sli",
             "planView":"{clearances_id}pv","planViewIgnore":"{clearances_id}pvi"}}"#
    )
}

fn document(shapes: &[String], clearances: &[String], nets: &[String], pairs: &[String]) -> Value {
    let text = format!(
        r#"{{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing",
             "shapes":[{}],"clearances":[{}],"nets":[{}],"pairs":[{}]}}"#,
        shapes.join(","),
        clearances.join(","),
        nets.join(","),
        pairs.join(",")
    );
    serde_json::from_str(&text).expect("the probe document parses")
}

/// One pair `p0` between two prices, judged from `shapes`.
fn one_pair(
    shapes: &[String],
    a: &[usize],
    b: &[usize],
    first: (&str, f64, bool),
    second: (&str, f64, bool),
) -> Value {
    document(
        shapes,
        &[clearances("p0", a, b)],
        &[
            net(first.0, first.1, first.2),
            net(second.0, second.1, second.2),
        ],
        &[pair("p0", first.0, second.0)],
    )
}

fn answered(document: &Value) -> Value {
    rule::project_document(document).expect("the document is answered")
}

fn refusal(document: &Value) -> String {
    rule::project_document(document)
        .expect_err("the document is refused")
        .to_string()
}

fn row_of(document: &Value) -> Value {
    let projection = answered(document);
    let rows = projection["pairs"].as_array().expect("pairs is an array");
    assert_eq!(rows.len(), 1, "one pair, one row");
    rows[0].clone()
}

fn distance_of(row: &Value) -> f64 {
    row["measured"]["distance"]
        .as_f64()
        .unwrap_or_else(|| panic!("the row states a measured distance: {row}"))
}

// -- the five exits --------------------------------------------------------

const TOL: f64 = 1e-9;

#[test]
fn two_ground_nets_are_one_node_whatever_the_gap() {
    // 1 mil apart, where the 0–15 V band wants 4: without the exemption this is
    // a shortfall. Both nets are grounds, so the pair is one node by definition.
    let row = row_of(&one_pair(
        &[disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 3.0, 0.0)],
        &[0],
        &[1],
        ("GND", 0.0, true),
        ("PGND", 0.0, true),
    ));
    assert_eq!(row["verdict"], "exempt_one_node");
    assert_eq!(row["severity"], Value::Null);
    assert_eq!(row["pitch"], false);
    // A silence row carries no numbers (contract §3).
    assert_eq!(row["judgedVolts"], Value::Null);
    assert_eq!(row["requiredMil"], Value::Null);
    // The reading is still stated: a silence row can be pinned.
    assert!((distance_of(&row) - 1.0).abs() <= TOL, "{row}");
}

#[test]
fn one_potential_and_coincident_copper_is_one_node() {
    // Two non-ground nets priced at 0 V whose copper touches on a shared layer:
    // the design joined them on purpose, so they are one conductor.
    let row = row_of(&one_pair(
        &[disc(1.0, 1, "", 100.0, 0.0), disc(1.0, 1, "", 101.0, 0.0)],
        &[0],
        &[1],
        ("N0A", 0.0, false),
        ("N0B", 0.0, false),
    ));
    assert_eq!(row["verdict"], "exempt_one_node");
    assert_eq!(row["severity"], Value::Null);
    assert_eq!(row["sameNominal"], true);
    assert_eq!(row["judgedVolts"], Value::Null);
    assert_eq!(row["requiredMil"], Value::Null);
    assert_eq!(distance_of(&row), 0.0);
}

#[test]
fn the_same_potential_qualifier_is_load_bearing_for_a_short() {
    // The same geometry at two *different* voltages is a short, not an
    // exemption — 126c's `+5V`/`GND` at 0.0 mil stays a WARN.
    let row = row_of(&one_pair(
        &[disc(1.0, 1, "", 400.0, 0.0), disc(1.0, 1, "", 401.0, 0.0)],
        &[0],
        &[1],
        ("+5V", 5.0, false),
        ("GND2", 0.0, true),
    ));
    assert_eq!(row["verdict"], "shortfall");
    assert_eq!(row["severity"], "WARN");
    assert_eq!(
        row["pitch"], false,
        "a short inside a footprint is still a WARN"
    );
    assert_eq!(distance_of(&row), 0.0);
}

#[test]
fn a_cross_layer_pair_is_unmeasurable_with_three_nulls() {
    // The two bodies project onto each other at 0.0 in plan view, but they share
    // no layer: that is a prepreg apart, and 127b drops the pair.
    let row = row_of(&one_pair(
        &[disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 2, "", 0.5, 0.0)],
        &[0],
        &[1],
        ("+24V", 24.0, false),
        ("N24", 0.0, false),
    ));
    assert_eq!(row["verdict"], "unmeasurable");
    assert_eq!(row["severity"], Value::Null);
    assert_eq!(row["judgedVolts"], Value::Null);
    assert_eq!(row["requiredMil"], Value::Null);
    assert_eq!(
        row["measured"],
        json!({"a": null, "b": null, "distance": null}),
        "an unmeasurable pair states all three nulls, never a mixture"
    );
    assert_eq!(
        row["external"],
        json!({"a": null, "b": null, "distance": null})
    );
}

#[test]
fn the_band_above_1000_v_is_band_unknown_and_an_info() {
    let row = row_of(&one_pair(
        &[disc(1.0, 1, "", 300.0, 0.0), disc(1.0, 1, "", 358.0, 0.0)],
        &[0],
        &[1],
        ("HVDC", 1200.0, false),
        ("N1200", 0.0, false),
    ));
    assert_eq!(row["verdict"], "band_unknown");
    assert_eq!(row["severity"], "INFO");
    assert_eq!(row["judgedVolts"], 1200.0);
    assert_eq!(row["requiredMil"], Value::Null, "the table does not answer");
    // The reading is still the measured one: the pair is judged, not dropped.
    // 58 mil centre to centre, less the two half mils of body it is measured
    // between.
    assert!((distance_of(&row) - 56.0).abs() <= TOL, "{row}");
}

#[test]
fn a_gap_that_meets_the_band_passes() {
    let row = row_of(&one_pair(
        &[disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 10.0, 0.0)],
        &[0],
        &[1],
        ("+24V", 24.0, false),
        ("N24", 0.0, false),
    ));
    assert_eq!(row["verdict"], "pass");
    assert_eq!(row["severity"], Value::Null);
    assert_eq!(row["judgedVolts"], 24.0);
    assert_eq!(row["requiredMil"], 4.0);
    assert!((distance_of(&row) - 8.0).abs() <= TOL, "{row}");
}

#[test]
fn a_same_nominal_pair_is_judged_by_its_swing_bound() {
    // Two 311 V switching-phase lines: the nominal difference is 0, and judging
    // *that* would put them in the 0–15 V band (4 mil). The swing bound is 311 V,
    // the 300–500 V band, 100 mil — which the 58 mil gap misses.
    let row = row_of(&one_pair(
        &[disc(1.0, 1, "", 200.0, 0.0), disc(1.0, 1, "", 260.0, 0.0)],
        &[0],
        &[1],
        ("HV", 311.0, false),
        ("U", 311.0, false),
    ));
    assert_eq!(row["verdict"], "shortfall");
    assert_eq!(row["severity"], "WARN");
    assert_eq!(row["sameNominal"], true);
    assert_eq!(row["judgedVolts"], 311.0, "the swing bound, not 0");
    assert_eq!(row["requiredMil"], 100.0);
    assert!((distance_of(&row) - 58.0).abs() <= TOL, "{row}");
}

// -- the footprint pitch (issue #85) ---------------------------------------

/// Two U1 pads 1 mil apart, plus one more element per net.
fn pitch_document(extra_a: Option<String>, extra_b: Option<String>) -> Value {
    let mut shapes = vec![disc(1.0, 1, "U1", 0.0, 0.0), disc(1.0, 1, "U1", 3.0, 0.0)];
    let mut a = vec![0];
    let mut b = vec![1];
    if let Some(shape) = extra_a {
        a.push(shapes.len());
        shapes.push(shape);
    }
    if let Some(shape) = extra_b {
        b.push(shapes.len());
        shapes.push(shape);
    }
    one_pair(&shapes, &a, &b, ("P3V3", 3.3, false), ("SIG", 0.0, false))
}

#[test]
fn a_pitch_whose_nearest_pair_outside_is_far_enough_is_an_info() {
    let row = row_of(&pitch_document(
        Some(disc(1.0, 1, "", 0.0, 20.0)),
        Some(disc(1.0, 1, "", 0.0, 28.0)),
    ));
    assert_eq!(row["verdict"], "shortfall");
    assert_eq!(row["severity"], "INFO");
    assert_eq!(row["pitch"], true);
    assert!((distance_of(&row) - 1.0).abs() <= TOL, "{row}");
    let external = row["external"]["distance"]
        .as_f64()
        .unwrap_or_else(|| panic!("a pitch row states its outside reading: {row}"));
    assert!((external - 6.0).abs() <= TOL, "{row}");
}

#[test]
fn a_pitch_whose_nearest_pair_outside_falls_short_is_a_warn() {
    let row = row_of(&pitch_document(
        Some(disc(1.0, 1, "", 0.0, 20.0)),
        Some(disc(1.0, 1, "", 0.0, 24.0)),
    ));
    assert_eq!(row["severity"], "WARN");
    assert_eq!(row["pitch"], true);
    let external = row["external"]["distance"]
        .as_f64()
        .unwrap_or_else(|| panic!("a pitch row states its outside reading: {row}"));
    assert!((external - 2.0).abs() <= TOL, "{row}");
}

#[test]
fn a_pitch_with_no_outside_pair_at_all_is_an_info() {
    // The other net's only other copper is on the far face: the plan-view
    // projection shares no layer, so the 127b drop applies to the outside
    // reading too, and a pitch must not turn into a WARN because of it.
    let row = row_of(&pitch_document(None, Some(disc(1.0, 2, "", 0.0, 40.0))));
    assert_eq!(row["verdict"], "shortfall");
    assert_eq!(row["severity"], "INFO");
    assert_eq!(row["pitch"], true);
    assert_eq!(
        row["external"],
        json!({"a": null, "b": null, "distance": null}),
        "no outside pair, three nulls"
    );
}

// -- the row contract ------------------------------------------------------

#[test]
fn the_projection_root_and_every_row_are_closed() {
    let projection = answered(&document(
        &[
            disc(1.0, 1, "", 0.0, 0.0),
            disc(1.0, 1, "", 3.0, 0.0),
            disc(1.0, 1, "", 100.0, 0.0),
            disc(1.0, 1, "", 110.0, 0.0),
        ],
        &[clearances("p0", &[0], &[1]), clearances("p1", &[2], &[3])],
        &[
            net("GND", 0.0, true),
            net("PGND", 0.0, true),
            net("+24V", 24.0, false),
            net("N24", 0.0, false),
        ],
        &[pair("p0", "GND", "PGND"), pair("p1", "+24V", "N24")],
    ));
    assert_eq!(projection["schema"], rule::RULE_SCHEMA);
    assert_eq!(projection["name"], rule::VOLTAGE_SPACING_RULE);
    let root = projection.as_object().expect("the projection is an object");
    assert_eq!(
        root.keys().map(String::as_str).collect::<HashSet<_>>(),
        HashSet::from(["name", "pairs", "schema"]),
        "the projection root is closed"
    );
    for row in projection["pairs"].as_array().expect("pairs is an array") {
        let fields = row.as_object().expect("a row is an object");
        assert_eq!(
            fields.keys().map(String::as_str).collect::<HashSet<_>>(),
            HashSet::from([
                "queryId",
                "verdict",
                "severity",
                "sameNominal",
                "judgedVolts",
                "requiredMil",
                "measured",
                "pitch",
                "external",
            ]),
            "a row is closed: {row}"
        );
        for group in ["measured", "external"] {
            let nearness = row[group].as_object().expect("a nearness is an object");
            assert_eq!(
                nearness.keys().map(String::as_str).collect::<HashSet<_>>(),
                HashSet::from(["a", "b", "distance"])
            );
            let stated: Vec<&Value> = nearness.values().collect();
            let nulls = stated.iter().filter(|value| value.is_null()).count();
            assert!(
                nulls == 0 || nulls == 3,
                "{group} states three nulls or three values, never a mixture: {row}"
            );
            if nulls == 0 {
                assert!(nearness["distance"].is_f64(), "{row}");
            }
        }
        let verdict = rule::parse_verdict(row["verdict"].as_str().expect("a verdict word"))
            .expect("every row states a verdict from the closed vocabulary");
        let reported = matches!(verdict, Verdict::Shortfall | Verdict::BandUnknown);
        assert_eq!(
            !row["severity"].is_null(),
            reported,
            "only a reported row carries a severity: {row}"
        );
        if reported {
            assert!(
                matches!(row["severity"].as_str(), Some("WARN") | Some("INFO")),
                "{row}"
            );
        }
        assert!(row["sameNominal"].is_boolean(), "{row}");
        // The number fields follow the verdict (contract §3): a row carries only
        // the numbers its exit used.
        let judged = matches!(
            verdict,
            Verdict::BandUnknown | Verdict::Pass | Verdict::Shortfall
        );
        assert_eq!(
            row["judgedVolts"].is_f64(),
            judged,
            "judgedVolts is stated by band_unknown/pass/shortfall only: {row}"
        );
        let banded = matches!(verdict, Verdict::Pass | Verdict::Shortfall);
        assert_eq!(
            row["requiredMil"].is_f64(),
            banded,
            "requiredMil is stated by pass/shortfall only: {row}"
        );
        // `external` is filled exactly when the row is a pitch: a silence row
        // asked for no outside reading and must not invent one.
        assert_eq!(
            row["pitch"].as_bool().expect("pitch is a boolean"),
            row["external"]["a"].is_number(),
            "an outside reading exists iff the pair is a footprint pitch: {row}"
        );
    }
}

#[test]
fn a_row_states_only_the_numbers_its_exit_used() {
    // Contract §3 「数字字段按 verdict 出场」: one document, all five exits.
    // `pass`/`shortfall` state the judged voltage and the band, `band_unknown`
    // states the voltage it could not look up and no band, and the two silence
    // exits state neither — the Python side refuses a silence row that arrives
    // carrying a number.
    let projection = answered(&document(
        &[
            disc(1.0, 1, "", 0.0, 0.0),
            disc(1.0, 1, "", 3.0, 0.0),
            disc(1.0, 1, "", 100.0, 0.0),
            disc(1.0, 1, "", 101.0, 0.0),
            disc(1.0, 1, "", 200.0, 0.0),
            disc(1.0, 1, "", 260.0, 0.0),
            disc(1.0, 1, "", 300.0, 0.0),
            disc(1.0, 1, "", 358.0, 0.0),
            disc(1.0, 1, "", 400.0, 0.0),
            disc(1.0, 1, "", 410.0, 0.0),
            disc(1.0, 1, "", 500.0, 0.0),
            disc(1.0, 2, "", 500.5, 0.0),
        ],
        &[
            clearances("grounds", &[0], &[1]),
            clearances("coincident", &[2], &[3]),
            clearances("swing", &[4], &[5]),
            clearances("band", &[6], &[7]),
            clearances("far", &[8], &[9]),
            clearances("faces", &[10], &[11]),
        ],
        &[
            net("GND", 0.0, true),
            net("PGND", 0.0, true),
            net("N0A", 0.0, false),
            net("N0B", 0.0, false),
            net("HV", 311.0, false),
            net("U", 311.0, false),
            net("HVDC", 1200.0, false),
            net("N1200", 0.0, false),
            net("+24V", 24.0, false),
            net("N24", 0.0, false),
            net("+5V", 5.0, false),
            net("N5", 0.0, false),
        ],
        &[
            pair("grounds", "GND", "PGND"),
            pair("coincident", "N0A", "N0B"),
            pair("swing", "HV", "U"),
            pair("band", "HVDC", "N1200"),
            pair("far", "+24V", "N24"),
            pair("faces", "+5V", "N5"),
        ],
    ));
    let rows = projection["pairs"].as_array().expect("pairs is an array");
    let expected: [(&str, Value, Value); 6] = [
        ("exempt_one_node", Value::Null, Value::Null),
        ("exempt_one_node", Value::Null, Value::Null),
        ("shortfall", json!(311.0), json!(100.0)),
        ("band_unknown", json!(1200.0), Value::Null),
        ("pass", json!(24.0), json!(4.0)),
        ("unmeasurable", Value::Null, Value::Null),
    ];
    assert_eq!(rows.len(), expected.len());
    for (row, (verdict, judged, band)) in rows.iter().zip(expected) {
        assert_eq!(row["verdict"], verdict, "{row}");
        assert_eq!(row["judgedVolts"], judged, "{row}");
        assert_eq!(row["requiredMil"], band, "{row}");
    }
}

#[test]
fn a_pitch_is_the_only_row_that_asks_for_an_outside_reading() {
    // The three non-pitch exits all state three nulls for `external`: nothing
    // asked, so nothing is invented.
    for (first, second, shapes, verdict) in [
        (
            ("GND", 0.0, true),
            ("PGND", 0.0, true),
            vec![disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 3.0, 0.0)],
            "exempt_one_node",
        ),
        (
            ("+24V", 24.0, false),
            ("N24", 0.0, false),
            vec![disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 2, "", 0.5, 0.0)],
            "unmeasurable",
        ),
        (
            ("+24V", 24.0, false),
            ("N24", 0.0, false),
            vec![disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 10.0, 0.0)],
            "pass",
        ),
    ] {
        let row = row_of(&one_pair(&shapes, &[0], &[1], first, second));
        assert_eq!(row["verdict"], verdict);
        assert_eq!(row["pitch"], false, "{row}");
        assert_eq!(
            row["external"],
            json!({"a": null, "b": null, "distance": null}),
            "{row}"
        );
    }
}

#[test]
fn rows_are_in_request_order_and_echo_their_query_ids() {
    let shapes = [
        disc(1.0, 1, "", 0.0, 0.0),
        disc(1.0, 1, "", 3.0, 0.0),
        disc(1.0, 1, "", 100.0, 0.0),
        disc(1.0, 1, "", 110.0, 0.0),
    ];
    let nets = [
        net("GND", 0.0, true),
        net("PGND", 0.0, true),
        net("+24V", 24.0, false),
        net("N24", 0.0, false),
    ];
    // The ids are deliberately not sorted: the rows follow the request, not the
    // names. (Python sorts the *pairs* before asking; the answer keeps that
    // order and does not re-sort.)
    let projection = answered(&document(
        &shapes,
        &[clearances("a", &[0], &[1]), clearances("b", &[2], &[3])],
        &nets,
        &[
            pair_with("p7", "GND", "PGND", "a"),
            pair_with("p3", "+24V", "N24", "b"),
            pair_with("p5", "GND", "N24", "b"),
        ],
    ));
    let ids: Vec<&str> = projection["pairs"]
        .as_array()
        .expect("pairs is an array")
        .iter()
        .map(|row| row["queryId"].as_str().expect("queryId"))
        .collect();
    assert_eq!(ids, ["p7", "p3", "p5"]);
}

#[test]
fn an_empty_document_projects_an_empty_answer() {
    let projection = answered(&document(&[], &[], &[], &[]));
    assert_eq!(projection["pairs"], json!([]));
    assert_eq!(projection["name"], "pcb-voltage-spacing");
}

// -- homology --------------------------------------------------------------

#[test]
fn the_distance_and_the_band_are_the_two_shared_answers() {
    // The same 311 V pair, measured and looked up outside this module. If a
    // second measurement or a second table ever appeared in `rule`, these two
    // numbers would part company with the originals.
    let shapes_json = [disc(1.0, 1, "", 200.0, 0.0), disc(1.0, 1, "", 260.0, 0.0)];
    let row = row_of(&one_pair(
        &shapes_json,
        &[0],
        &[1],
        ("HV", 311.0, false),
        ("U", 311.0, false),
    ));

    let shapes = vec![
        Shape::new(
            vec![vec![Point::new(200.0, 0.0)]],
            1.0,
            [1_i64].into_iter().collect(),
            String::new(),
            false,
        ),
        Shape::new(
            vec![vec![Point::new(260.0, 0.0)]],
            1.0,
            [1_i64].into_iter().collect(),
            String::new(),
            false,
        ),
    ];
    let (distance, a, b) = best_pair(&shapes, &[0], &[1], true, false)
        .expect("the same-layer query is measurable")
        .expect("the pair has a distance");
    assert_eq!(row["measured"]["a"].as_u64(), Some(a as u64));
    assert_eq!(row["measured"]["b"].as_u64(), Some(b as u64));
    assert_eq!(
        distance_of(&row),
        distance,
        "the row states geometry's answer"
    );

    let judged = row["judgedVolts"].as_f64().expect("judged voltage");
    let required = required_spacing_mil(judged).expect("the table answers 311 V");
    assert_eq!(
        row["requiredMil"].as_f64(),
        Some(required),
        "the row states review-math's answer"
    );
    assert_eq!(required, 100.0);

    // The same number through the `review-math` batch surface, which is what
    // `require` used to spend a second process on: one query, one `value`.
    let batch: Value = serde_json::from_str(
        r#"{"schema":"boardwise.review-math-sample/1","name":"probe","queries":[
             {"queryId":"q0","operation":"required_spacing_mil","differentialVolts":311.0}]}"#,
    )
    .expect("the probe batch parses");
    let projected = boardwise_core::review_math::project_batch(&batch).expect("the batch answers");
    assert_eq!(projected["results"][0]["value"].as_f64(), Some(required));

    // The margin test is the same inequality the row's verdict came from.
    assert!(distance + 1e-9 < required, "{distance} vs {required}");
    assert_eq!(row["verdict"], "shortfall");
}

#[test]
fn the_verdict_and_severity_vocabularies_are_closed() {
    let words: Vec<&str> = Verdict::ALL.iter().map(|verdict| verdict.word()).collect();
    assert_eq!(
        words,
        [
            "exempt_one_node",
            "unmeasurable",
            "band_unknown",
            "pass",
            "shortfall"
        ]
    );
    for verdict in Verdict::ALL {
        assert_eq!(rule::parse_verdict(verdict.word()).unwrap(), verdict);
    }
    let message = rule::parse_verdict("ok")
        .expect_err("an unknown verdict is refused")
        .to_string();
    assert!(message.contains("\"ok\""), "{message}");
    assert!(message.contains("exempt_one_node"), "{message}");
    assert_eq!(Severity::Warn.word(), "WARN");
    assert_eq!(Severity::Info.word(), "INFO");
}

// -- the record rejections -------------------------------------------------

#[test]
fn the_root_is_closed_and_dispatched_on_name() {
    let parsed = |text: &str| -> Value { serde_json::from_str(text).unwrap() };
    for (text, needle) in [
        (
            r#"{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing",
                "shapes":[],"clearances":[],"nets":[],"pairs":[],"queries":[]}"#,
            "extra \"queries\"",
        ),
        (
            r#"{"schema":"boardwise.review-rule/2","name":"pcb-voltage-spacing",
                "shapes":[],"clearances":[],"nets":[],"pairs":[]}"#,
            "unsupported review-rule schema",
        ),
        (
            r#"{"schema":"boardwise.review-rule/1","name":"",
                "shapes":[],"clearances":[],"nets":[],"pairs":[]}"#,
            "non-empty name",
        ),
        (
            r#"{"schema":"boardwise.review-rule/1","name":"pcb-track-ampacity",
                "shapes":[],"clearances":[],"nets":[],"pairs":[]}"#,
            "unknown rule name \"pcb-track-ampacity\"",
        ),
        (
            r#"{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing",
                "shapes":[],"clearances":[],"nets":[]}"#,
            "pairs array",
        ),
        (
            r#"{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing",
                "shapes":{},"clearances":[],"nets":[],"pairs":[]}"#,
            "shapes as an array",
        ),
    ] {
        let message = refusal(&parsed(text));
        assert!(
            message.contains(needle),
            "{message} did not name {needle:?}"
        );
    }
    // The body may not be an object at all.
    let message = refusal(&json!([1, 2, 3]));
    assert!(message.contains("JSON object"), "{message}");
}

#[test]
fn every_record_is_closed_and_typed() {
    let shapes = [disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 3.0, 0.0)];
    let clearance = clearances("p0", &[0], &[1]);
    let nets = [net("GND", 0.0, true), net("PGND", 0.0, true)];
    let pair_row = pair("p0", "GND", "PGND");
    let build = |shapes: &[String], clearance: &str, nets: &[String], pairs: &[String]| {
        document(shapes, &[clearance.to_owned()], nets, pairs)
    };

    // The well-formed document this test then breaks one field at a time.
    assert!(
        rule::project_document(&build(
            &shapes,
            &clearance,
            &nets,
            std::slice::from_ref(&pair_row),
        ))
        .is_ok()
    );

    // A shape row's field of the wrong type, and two fields that must be finite
    // numbers where they are stated.
    for (shape, needle) in [
        (
            disc(1.0, 1, "", 0.0, 0.0).replace("\"isPour\":false", "\"isPour\":\"no\""),
            "isPour",
        ),
        (
            disc(1.0, 1, "", 0.0, 0.0).replace("\"radius\":1", "\"radius\":1e999"),
            "finite",
        ),
        (
            disc(1.0, 1, "", 0.0, 0.0).replace("\"layers\":[1]", "\"layers\":[1,2.5]"),
            "integer layer id",
        ),
    ] {
        let message = refusal(&build(
            &[shape, shapes[1].clone()],
            &clearance,
            &nets,
            std::slice::from_ref(&pair_row),
        ));
        assert!(
            message.contains(needle),
            "{message} did not name {needle:?}"
        );
    }

    // A clearance row with an extra field, a net with a string voltage and a pair
    // with a missing query id read as three separate refusals.
    let bad_clearance = clearance.replace(
        "\"ignoreWithinComponent\":false}",
        "\"ignoreWithinComponent\":false,\"x\":1}",
    );
    let message = refusal(&build(
        &shapes,
        &bad_clearance,
        &nets,
        std::slice::from_ref(&pair_row),
    ));
    assert!(message.contains("extra \"x\""), "{message}");

    let bad_nets = [
        net("GND", 0.0, true),
        r#"{"net":"PGND","volts":"0","isGround":true}"#.to_owned(),
    ];
    let message = refusal(&build(
        &shapes,
        &clearance,
        &bad_nets,
        std::slice::from_ref(&pair_row),
    ));
    assert!(message.contains("nets[1].volts"), "{message}");

    let message = refusal(&build(
        &shapes,
        &clearance,
        &nets,
        &[r#"{"queryId":"p0","netA":"GND","netB":"PGND","sameLayer":"p0sl"}"#.to_owned()],
    ));
    assert!(
        message.contains("missing the required field \"sameLayerIgnore\""),
        "{message}"
    );

    // An index past the shape list is refused by the clearances decoder, before
    // any pair is measured.
    let message = refusal(&build(
        &shapes,
        &clearances("p0", &[0], &[9]),
        &nets,
        &[pair_row],
    ));
    assert!(message.contains("shape index 9"), "{message}");
}

#[test]
fn nets_and_pairs_resolve_by_name_and_only_once() {
    let shapes = [disc(1.0, 1, "", 0.0, 0.0), disc(1.0, 1, "", 3.0, 0.0)];
    let clearance = clearances("p0", &[0], &[1]);
    let build = |nets: &[String], pairs: &[String]| {
        document(&shapes, std::slice::from_ref(&clearance), nets, pairs)
    };

    let message = refusal(&build(
        &[net("GND", 0.0, true), net("GND", 0.0, true)],
        &[pair("p0", "GND", "GND")],
    ));
    assert!(message.contains("repeats an earlier net"), "{message}");

    let message = refusal(&build(
        &[net("GND", 0.0, true)],
        &[pair("p0", "GND", "PGND")],
    ));
    assert!(
        message.contains("names net \"PGND\", which `nets` does not price"),
        "{message}"
    );

    let message = refusal(&build(
        &[net("GND", 0.0, true), net("PGND", 0.0, true)],
        &[pair("p0", "GND", "GND")],
    ));
    assert!(message.contains("on both sides"), "{message}");

    let message = refusal(&build(
        &[net("GND", 0.0, true), net("PGND", 0.0, true)],
        &[pair("p0", "GND", "PGND").replace(
            "\"planViewIgnore\":\"p0pvi\"",
            "\"planViewIgnore\":\"p0zzz\"",
        )],
    ));
    assert!(
        message.contains("names clearance \"p0zzz\", which `clearances` does not state"),
        "{message}"
    );

    let message = refusal(&build(
        &[net("GND", 0.0, true), net("PGND", 0.0, true)],
        &[pair("p0", "GND", "PGND"), pair("p0", "GND", "PGND")],
    ));
    assert!(message.contains("repeats an earlier queryId"), "{message}");

    let message = refusal(&build(
        &[r#"{"net":"","volts":0.0,"isGround":true}"#.to_owned()],
        &[],
    ));
    assert!(message.contains("non-empty net name"), "{message}");
}

#[test]
fn the_ceilings_are_refused_before_any_pair_is_measured() {
    // Clearances: 4096 are answered, 4097 are refused by name. Empty index lists
    // keep this a count test rather than a measurement test.
    let clearance_rows = |count: usize| -> Vec<String> {
        (0..count)
            .map(|index| {
                format!(
                    r#"{{"queryId":"c{index}","a":[],"b":[],"sameLayerOnly":true,
                         "ignoreWithinComponent":false}}"#
                )
            })
            .collect()
    };
    let at_the_line = document(&[], &clearance_rows(rule::RULE_CLEARANCE_LIMIT), &[], &[]);
    assert!(rule::project_document(&at_the_line).is_ok());
    let message = refusal(&document(
        &[],
        &clearance_rows(rule::RULE_CLEARANCE_LIMIT + 1),
        &[],
        &[],
    ));
    assert!(message.contains("4097"), "{message}");
    assert!(message.contains("4096"), "{message}");

    // Pairs: one clearance quadruple reused by every pair (many pairs may share
    // one), two prices, 4096 rows answered and 4097 refused.
    let nets = [net("GND", 0.0, true), net("PGND", 0.0, true)];
    let shared = clearances("c0", &[], &[]);
    let pair_rows = |count: usize| -> Vec<String> {
        (0..count)
            .map(|index| pair_with(&format!("p{index}"), "GND", "PGND", "c0"))
            .collect()
    };
    let at_the_line = document(
        &[],
        std::slice::from_ref(&shared),
        &nets,
        &pair_rows(rule::RULE_PAIR_LIMIT),
    );
    let answered = rule::project_document(&at_the_line).expect("4096 pairs are answered");
    assert_eq!(
        answered["pairs"]
            .as_array()
            .expect("pairs is an array")
            .len(),
        rule::RULE_PAIR_LIMIT
    );
    let message = refusal(&document(
        &[],
        &[shared],
        &nets,
        &pair_rows(rule::RULE_PAIR_LIMIT + 1),
    ));
    assert!(message.contains("4097"), "{message}");
    assert!(message.contains("net pairs"), "{message}");

    // The candidate-pair budget. All four variants of one pair are queries of
    // their own, so they all count: 2001 x 2001 is 4 004 001 each, 16 016 004
    // for the quadruple, over the 16 000 000 line. Nothing is measured — the
    // refusal is the whole answer, which is why this test is fast.
    let shapes: Vec<String> = (0..2001).map(|_| disc(0.0, 1, "", 0.0, 0.0)).collect();
    let indices: Vec<usize> = (0..2001).collect();
    let message = refusal(&document(
        &shapes,
        &[clearances("p0", &indices, &indices)],
        &nets,
        &[pair("p0", "GND", "PGND")],
    ));
    assert!(message.contains("16016004"), "{message}");
    assert!(message.contains("16000000"), "{message}");
}

#[test]
fn a_repeated_clearance_id_is_refused_too() {
    let message = refusal(&document(
        &[],
        &[
            r#"{"queryId":"c0","a":[],"b":[],"sameLayerOnly":true,"ignoreWithinComponent":false}"#
                .to_owned(),
            r#"{"queryId":"c0","a":[],"b":[],"sameLayerOnly":false,"ignoreWithinComponent":true}"#
                .to_owned(),
        ],
        &[],
        &[],
    ));
    assert!(message.contains("repeats an earlier queryId"), "{message}");
}

#[test]
fn project_json_answers_the_same_and_caps_the_body() {
    let text = format!(
        r#"{{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing",
             "shapes":[{},{}],"clearances":[{}],"nets":[{},{}],"pairs":[{}]}}"#,
        disc(1.0, 1, "", 0.0, 0.0),
        disc(1.0, 1, "", 3.0, 0.0),
        clearances("p0", &[0], &[1]),
        net("GND", 0.0, true),
        net("PGND", 0.0, true),
        pair("p0", "GND", "PGND")
    );
    let from_text = rule::project_json(text.as_bytes()).expect("the body is answered");
    let from_value = rule::project_document(&serde_json::from_str(&text).unwrap()).unwrap();
    assert_eq!(from_text, from_value);

    // One byte over the ceiling is refused before the parse; a body exactly at
    // the ceiling is read and refused as bad JSON — a different refusal.
    let over = vec![b' '; rule::RULE_INPUT_LIMIT_BYTES + 1];
    let message = rule::project_json(&over)
        .expect_err("over the cap")
        .to_string();
    assert!(message.contains("byte limit"), "{message}");
    let at = vec![b' '; rule::RULE_INPUT_LIMIT_BYTES];
    let message = rule::project_json(&at).expect_err("not JSON").to_string();
    assert!(!message.contains("byte limit"), "{message}");
    assert!(message.contains("JSON"), "{message}");
}

#[test]
fn a_non_finite_number_anywhere_in_the_body_is_refused() {
    // A field no accessor reads still may not be `inf`: the document walk states
    // the rule for the whole body, and names this surface.
    let body = r#"{"schema":"boardwise.review-rule/1","name":"pcb-voltage-spacing",
             "shapes":[],"clearances":[],"nets":[],"pairs":[],"probe":1e999}"#;
    let message = rule::project_json(body.as_bytes())
        .expect_err("the number has no finite value")
        .to_string();
    assert!(message.contains("review-rule"), "{message}");
    assert!(message.contains("non-finite"), "{message}");
}
