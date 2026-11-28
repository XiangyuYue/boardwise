//! The copper geometry two real consumers share — 621D.
//!
//! A field-for-field port of the measuring half of `boardwise.core.measure`:
//! the capsule distance (`_capsule_distance`), the box-bounded edge sweep
//! (`_edge_distance`), solid containment over a pour's rings (`_point_in_solid`),
//! the closest pair across two shape lists (`_best_pair`) and the connectivity
//! touching test (`_touching`). Nothing here knows what a net is, which rule is
//! asking, or what a finding says: that is the two consumers' job
//! (`pcb-voltage-spacing` and `core.measure.pour_connectivity`), and this module
//! is not them.
//!
//! Three rules carry the whole contract:
//!
//! 1. **The shape is rebuilt from `rings` and `radius`, never trusted.** The
//!    caller states a ring list (`[outline, void, …]`, already normalised by
//!    Python's `_shape_rings`), the half width and the business identity that the
//!    measurement needs (layers, component, pour-or-not). The bbox, the per-ring
//!    boxes, the witness set, the packed-and-sorted edges, `min_xs` and `maxDx`
//!    are all derived here, in the same order Python derives them at
//!    `_Shape.__init__`, because they are exactly the fields the exact tests read.
//! 2. **Every comparison keeps Python's spelling.** The sweep's `<`/`>=`/`1e-9`
//!    window, the stable `min_x` sort, the strict `<` that makes the *first*
//!    equidistant pair win, the `<= 1e-9` touch threshold, `hypot` for every
//!    norm: an off-by-epsilon or a `<=` here would flip an element's identity or
//!    an island's membership on a real board, which is the one thing this port
//!    may not do.
//! 3. **A measurement that does not exist is refused, not invented.** Two
//!    shapes with no edges have no edge-to-edge minimum (Python's `min()` over an
//!    empty iterable raises), so this surface refuses the query by name instead
//!    of answering `0.0`; an unmeasurable containment pair answers *null*, never
//!    `inf`; an empty shape list answers *null*, never a made-up zero.
//!
//! The document is `boardwise.review-geometry/1` (§3 of
//! `tasks/621d_geometry_rust.md`); the projection is the same tag with
//! `clearances` and `connectivities` in query order. A `clearance` row is
//! `{queryId, a, b, distance}` — the closest pair's **document** shape indices
//! and the capsule gap, all three `null` when no pair could be measured. A
//! `connectivity` row is `{queryId, touching}` with the `[i, j]` pairs, i/j being
//! the document indices the query's own `shapes` list named, in the order the
//! original double loop reaches them (`i` before `j`, `i < j` positionally).
//!
//! Every root and row field is closed and required, `queryId` is unique across
//! the whole document, and indices, types and finiteness are checked before any
//! pair is measured. Two ceilings hold the work down, both refused before the
//! computation: [`GEOMETRY_QUERY_LIMIT`] output queries and
//! [`MAX_INTERNAL_PAIRS`] candidate pairs (see [`internal_pair_budget`]).
//! [`project_json`] adds the byte ceiling [`GEOMETRY_INPUT_LIMIT_BYTES`] and,
//! like `review-math`, reads no schema file, case book or repository root.

use std::collections::HashSet;

use serde_json::{Map, Value, json};

use crate::{ContractError, Result};

/// Input tag **and** output tag of one geometry document.
pub const GEOMETRY_SCHEMA: &str = "boardwise.review-geometry/1";

/// The largest body [`project_json`] will read: 64 MiB.
///
/// A **refusal**, never a truncation: a longer body is not partially answered,
/// because a partial geometry answer read as a whole one is a wrong island.
pub const GEOMETRY_INPUT_LIMIT_BYTES: usize = 64 * 1024 * 1024;

/// The most **output queries** one document may state: 4096.
///
/// Counted over `clearances` and `connectivities` together — they are one answer
/// per query either way, and the byte ceiling above is not a query ceiling.
pub const GEOMETRY_QUERY_LIMIT: usize = 4096;

/// The most candidate pairs one document may ask to measure: 16 000 000.
///
/// A clearance query measures `len(a)·len(b)` pairs and a connectivity query
/// `n(n-1)/2`, so a document can state a handful of queries that cost a billion
/// segment pairs. `ROBOT`'s four spacing variants ask 172 476 in total, well below
/// this line; the ceiling exists to refuse a request
/// built to burn the timeout, and it is refused **before** the first pair is
/// measured (see [`internal_pair_budget`]).
pub const MAX_INTERNAL_PAIRS: u128 = 16_000_000;

/// `point_in_polygon`'s 「on the edge counts as inside」 tolerance, and the
/// widening `_point_in_solid` gives its box prefilter so an on-edge point is
/// never rejected there. Same 1e-9 as `measure.py`.
const ON_EDGE_EPSILON: f64 = 1e-9;

/// `point_segment_distance`'s degenerate-edge guard (`length_sq <= 1e-18`): an
/// edge that short is a point, and the distance to it is the distance to `a`.
const POINT_SEGMENT_EPSILON: f64 = 1e-18;

/// The sweep's window slack: it keeps the box window a hair wide so float
/// rounding in the box bounds can never drop a pair whose exact distance would
/// tie the minimum.
const SWEEP_EPSILON: f64 = 1e-9;

/// `_touching`'s 「the bodies meet」 threshold, and the coarse box gap that proves
/// separation (`_bbox_distance > 1e-9`).
const TOUCH_EPSILON: f64 = 1e-9;

fn shape(message: impl Into<String>) -> ContractError {
    ContractError::Shape(message.into())
}

pub(crate) fn type_name(value: &Value) -> &'static str {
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
pub(crate) fn canonical_hint(value: &Value) -> String {
    let text = serde_json::to_string(value).unwrap_or_else(|_| "?".to_owned());
    if text.chars().count() > 32 {
        let mut cut: String = text.chars().take(32).collect();
        cut.push('…');
        cut
    } else {
        text
    }
}

// ---------------------------------------------------------------------------
// the norm Python actually computes
// ---------------------------------------------------------------------------

/// A double-double pair, CPython's `DoubleLength` (`Modules/mathmodule.c`).
#[derive(Clone, Copy, Debug)]
struct DoubleLength {
    hi: f64,
    lo: f64,
}

/// Error-free `a + b` for `|a| >= |b|` (CPython's `dl_fast_sum`, Algorithm 1.1).
fn dl_fast_sum(a: f64, b: f64) -> DoubleLength {
    let x = a + b;
    let y = (a - x) + b;
    DoubleLength { hi: x, lo: y }
}

/// Split `x` into two halves whose sum is exactly `x` (CPython's `dl_split`,
/// Dekker 5.5/5.6, Veltkamp constant `2**27 + 1`).
fn dl_split(x: f64) -> DoubleLength {
    let t = x * 134_217_729.0;
    let hi = t - (t - x);
    let lo = x - hi;
    DoubleLength { hi, lo }
}

/// Error-free `x * y` (CPython's `dl_mul`, Dekker 5.12 — the build that does not
/// trust the platform's `fma`). Both spellings of the error-free product agree
/// bit for bit, and this one needs no `fma` and no target feature.
fn dl_mul(x: f64, y: f64) -> DoubleLength {
    let xx = dl_split(x);
    let yy = dl_split(y);
    let p = xx.hi * yy.hi;
    let q = xx.hi * yy.lo + xx.lo * yy.hi;
    let z = p + q;
    let zz = p - z + q + xx.lo * yy.lo;
    DoubleLength { hi: z, lo: zz }
}

/// `2^k` for an integer `k` in the range a finite double's exponent reaches.
fn power_of_two(k: i32) -> f64 {
    2.0_f64.powi(k)
}

/// `frexp`'s exponent for a **normal positive** finite double.
fn frexp_exponent(value: f64) -> i32 {
    let bits = value.to_bits();
    let raw = ((bits >> 52) & 0x7ff) as i32;
    // `value = m · 2**e` with `m` in [0.5, 1): the stored exponent already has
    // the 1023 bias and the extra 1 that `frexp` folds into the mantissa.
    raw - 1022
}

/// CPython's `math.hypot(x, y)`, to the last bit.
///
/// **Why this is not `f64::hypot`.** `math.hypot` is not the C library's
/// `hypot`: CPython computes it in `vector_norm` — the argument scaled by an
/// exact power of two, every square taken as an error-free double-double, the
/// sum compensated, and one Newton step applied at the end. That is a
/// *different* double from `sqrt(x*x + y*y)` and, on this platform, a different
/// double from the CRT's `hypot` by one or two ulp. The Python side is the
/// authority for this measurement, and `pcb-voltage-spacing` compares distances
/// against thresholds: a 2-ulp gap is not a rounding detail to be waved through,
/// so the arithmetic is ported, not approximated.
///
/// `x` and `y` are finite here — the document refuses a non-finite coordinate —
/// so the NaN and infinity arms of `hypot` are not reachable from a projection,
/// but they are still answered the way CPython answers them.
pub fn python_hypot(x: f64, y: f64) -> f64 {
    let ax = x.abs();
    let ay = y.abs();
    if ax.is_nan() || ay.is_nan() {
        return f64::NAN;
    }
    if ax.is_infinite() || ay.is_infinite() {
        return f64::INFINITY;
    }
    let max = if ax > ay { ax } else { ay };
    if max == 0.0 {
        return max;
    }
    vector_norm_two(x, y, max)
}

/// CPython's `vector_norm` for the two-coordinate case that `hypot` and `dist`
/// always produce here.
fn vector_norm_two(x: f64, y: f64, max: f64) -> f64 {
    // A subnormal maximum: `ldexp(1.0, -max_e)` would overflow the exponent, so
    // CPython rescales both coordinates by `DBL_MIN` and recurses (the assert in
    // the C source is exactly this branch).
    if max < f64::MIN_POSITIVE {
        let scaled_max = max / f64::MIN_POSITIVE;
        return f64::MIN_POSITIVE
            * vector_norm_two(x / f64::MIN_POSITIVE, y / f64::MIN_POSITIVE, scaled_max);
    }
    let max_e = frexp_exponent(max);
    let scale = power_of_two(-max_e);
    let mut csum = 1.0_f64;
    let mut frac1 = 0.0_f64;
    let mut frac2 = 0.0_f64;
    for coordinate in [x, y] {
        let scaled = coordinate * scale;
        let square = dl_mul(scaled, scaled);
        let sum = dl_fast_sum(csum, square.hi);
        csum = sum.hi;
        frac1 += square.lo;
        frac2 += sum.lo;
    }
    let mut h = (csum - 1.0 + (frac1 + frac2)).sqrt();
    let correction = dl_mul(-h, h);
    let sum = dl_fast_sum(csum, correction.hi);
    csum = sum.hi;
    frac1 += correction.lo;
    frac2 += sum.lo;
    let residual = csum - 1.0 + (frac1 + frac2);
    // One differential (Newton) correction step, as CPython applies it.
    h += residual / (2.0 * h);
    h / scale
}

// ---------------------------------------------------------------------------
// points and boxes
// ---------------------------------------------------------------------------

/// One vertex in mils, the plane Python's `Point` lives in.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Point {
    pub x: f64,
    pub y: f64,
}

impl Point {
    pub fn new(x: f64, y: f64) -> Self {
        Self { x, y }
    }
}

/// One axis-aligned box in mils (`boardwise.core.geometry.BBox`).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BBox {
    pub min_x: f64,
    pub min_y: f64,
    pub max_x: f64,
    pub max_y: f64,
}

impl BBox {
    /// The box of `points`, or `None` when there is no point at all.
    ///
    /// A ring with no points has no box, and `_Shape` keeps that as its own
    /// per-ring state: an empty outline holds no copper and an empty void holds
    /// nothing to exclude, which is not the same as a degenerate box at the
    /// origin.
    pub fn from_points(points: &[Point]) -> Option<Self> {
        let mut iter = points.iter();
        let first = *iter.next()?;
        let mut box_ = Self {
            min_x: first.x,
            min_y: first.y,
            max_x: first.x,
            max_y: first.y,
        };
        for point in iter {
            if point.x < box_.min_x {
                box_.min_x = point.x;
            }
            if point.y < box_.min_y {
                box_.min_y = point.y;
            }
            if point.x > box_.max_x {
                box_.max_x = point.x;
            }
            if point.y > box_.max_y {
                box_.max_y = point.y;
            }
        }
        Some(box_)
    }

    pub fn union(self, other: Self) -> Self {
        Self {
            min_x: if other.min_x < self.min_x {
                other.min_x
            } else {
                self.min_x
            },
            min_y: if other.min_y < self.min_y {
                other.min_y
            } else {
                self.min_y
            },
            max_x: if other.max_x > self.max_x {
                other.max_x
            } else {
                self.max_x
            },
            max_y: if other.max_y > self.max_y {
                other.max_y
            } else {
                self.max_y
            },
        }
    }

    /// The box widened by `radius` on every side — the Minkowski sum of the box
    /// with the radius disc, which is the box of the capsule's own body.
    pub fn inflate(self, radius: f64) -> Self {
        Self {
            min_x: self.min_x - radius,
            min_y: self.min_y - radius,
            max_x: self.max_x + radius,
            max_y: self.max_y + radius,
        }
    }

    /// Minimum distance between two boxes, 0 when they overlap (`_bbox_distance`).
    ///
    /// With the capsule's own box this is a **proven lower bound** on the
    /// copper-to-copper gap, which is what makes both coarse rejects sound.
    pub fn distance(self, other: Self) -> f64 {
        let dx = axis_gap(other.min_x, other.max_x, self.min_x, self.max_x).max(0.0);
        let dy = axis_gap(other.min_y, other.max_y, self.min_y, self.max_y).max(0.0);
        python_hypot(dx, dy)
    }
}

/// The gap between two intervals on one axis: `max(b_min - a_max, a_min - b_max)`.
///
/// **This is a `max` on purpose.** A box-bound prune needs a **lower bound** on
/// the pair's distance, and for two segments the larger of the two one-sided
/// gaps is what bounds it from below when the intervals are disjoint; taking the
/// smaller one would under-bound the gap, so a pair that must be measured would be
/// skipped, and the published minimum would be a distance the geometry does not
/// have. (`min` only ever looks correct because it prunes *less*: the answer stays
/// right by luck while the prune stops proving anything — the sweep's window is
/// then doing all the work.)
///
/// The value is negative when the intervals overlap by that much, which is what
/// `_edge_distance` compares against `best` directly.
fn axis_gap(a_min: f64, a_max: f64, b_min: f64, b_max: f64) -> f64 {
    let forward = b_min - a_max;
    let backward = a_min - b_max;
    if backward > forward {
        backward
    } else {
        forward
    }
}

/// One shape edge packed with its own box: `(min_x, min_y, max_x, max_y, p1, p2)`
/// in `measure.py`, sorted by `min_x`.
#[derive(Clone, Copy, Debug)]
pub struct Edge {
    pub min_x: f64,
    pub min_y: f64,
    pub max_x: f64,
    pub max_y: f64,
    pub p1: Point,
    pub p2: Point,
}

// ---------------------------------------------------------------------------
// the shape
// ---------------------------------------------------------------------------

/// One copper element reduced to a centreline capsule over its rings.
///
/// `rings` is `[outline, void, …]` exactly as the caller normalised it; `radius`
/// is the half width; `layers` is the copper-layer set as a set (Python's
/// `set[int]`, duplicates already impossible); `component` names the placement a
/// pad belongs to (`""` for a track, a via or a pour) and only the
/// `ignoreWithinComponent` filter reads it; `is_pour` marks the filled polygon
/// whose *solid* interior (outline minus voids) counts as copper.
///
/// Everything the exact tests look up is derived at construction, in Python's
/// order, from those rings alone: `bbox` (the union of every ring's box, inflated
/// by `radius` when it is positive), `ring_boxes` (the containment prefilter),
/// `witness` (every ring vertex, in ring order), `edges_sorted` (every ring's
/// closed edge list, packed and **stably** sorted by `min_x`), `min_xs` and
/// `max_dx`.
#[derive(Clone, Debug)]
pub struct Shape {
    pub radius: f64,
    pub layers: HashSet<i64>,
    pub component: String,
    pub is_pour: bool,
    pub rings: Vec<Vec<Point>>,
    pub bbox: Option<BBox>,
    pub ring_boxes: Vec<Option<BBox>>,
    pub witness: Vec<Point>,
    pub edges_sorted: Vec<Edge>,
    pub min_xs: Vec<f64>,
    pub max_dx: f64,
}

impl Shape {
    pub fn new(
        rings: Vec<Vec<Point>>,
        radius: f64,
        layers: HashSet<i64>,
        component: String,
        is_pour: bool,
    ) -> Self {
        let mut bbox: Option<BBox> = None;
        let mut ring_boxes: Vec<Option<BBox>> = Vec::with_capacity(rings.len());
        for ring in &rings {
            let ring_box = BBox::from_points(ring);
            if let Some(found) = ring_box {
                bbox = Some(match bbox {
                    None => found,
                    Some(current) => current.union(found),
                });
            }
            ring_boxes.push(ring_box);
        }
        // Only a positive radius widens the box, as `_Shape.__init__` does: this
        // is the capsule's body, and a zero half width's body is the centreline.
        let bbox = if radius > 0.0 {
            bbox.map(|box_| box_.inflate(radius))
        } else {
            bbox
        };
        let witness: Vec<Point> = rings.iter().flatten().copied().collect();
        let mut edges_sorted: Vec<Edge> = Vec::new();
        for ring in &rings {
            let count = ring.len();
            for index in 0..count {
                let p1 = ring[index];
                let p2 = ring[(index + 1) % count];
                // The pack keeps the segment's own endpoints and its box corners,
                // which is the order `measure.py` compares them in.
                let (min_x, max_x) = if p1.x < p2.x {
                    (p1.x, p2.x)
                } else {
                    (p2.x, p1.x)
                };
                let (min_y, max_y) = if p1.y < p2.y {
                    (p1.y, p2.y)
                } else {
                    (p2.y, p1.y)
                };
                edges_sorted.push(Edge {
                    min_x,
                    min_y,
                    max_x,
                    max_y,
                    p1,
                    p2,
                });
            }
        }
        // A **stable** sort by `min_x` alone, exactly `packed.sort(key=...`): two
        // edges sharing a left edge keep the ring order Python keeps, so an
        // equidistant pair is found in the same order in both languages.
        edges_sorted.sort_by(|left, right| {
            left.min_x
                .partial_cmp(&right.min_x)
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        let min_xs: Vec<f64> = edges_sorted.iter().map(|edge| edge.min_x).collect();
        let max_dx = edges_sorted.iter().fold(0.0_f64, |widest, edge| {
            let width = edge.max_x - edge.min_x;
            if width > widest { width } else { widest }
        });
        Self {
            radius,
            layers,
            component,
            is_pour,
            rings,
            bbox,
            ring_boxes,
            witness,
            edges_sorted,
            min_xs,
            max_dx,
        }
    }
}

// ---------------------------------------------------------------------------
// the primitives
// ---------------------------------------------------------------------------

/// Distance from point `p` to segment `ab` (`point_segment_distance`).
///
/// The guard is `length_sq <= 1e-18`, not `== 0.0`: an edge shorter than 1e-9 mil
/// is float noise between two vertices meant to be one, and the squared length of
/// a non-zero edge shorter than ~1e-162 mil underflows to 0.0 and would divide by
/// zero. An edge that short is a point, and the distance to it is the distance to
/// `a`.
pub fn point_segment_distance(p: Point, a: Point, b: Point) -> f64 {
    let dx = b.x - a.x;
    let dy = b.y - a.y;
    let length_sq = dx * dx + dy * dy;
    if length_sq <= POINT_SEGMENT_EPSILON {
        return python_hypot(p.x - a.x, p.y - a.y);
    }
    let t = (((p.x - a.x) * dx + (p.y - a.y) * dy) / length_sq).clamp(0.0, 1.0);
    python_hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
}

fn cross(o: Point, a: Point, b: Point) -> f64 {
    (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
}

fn on_segment(a: Point, b: Point, p: Point) -> bool {
    let epsilon = ON_EDGE_EPSILON;
    (a.x.min(b.x) - epsilon..=a.x.max(b.x) + epsilon).contains(&p.x)
        && (a.y.min(b.y) - epsilon..=a.y.max(b.y) + epsilon).contains(&p.y)
}

/// Proper or touching intersection of `p1p2` and `p3p4` (`_segments_intersect`).
pub fn segments_intersect(p1: Point, p2: Point, p3: Point, p4: Point) -> bool {
    let d1 = cross(p3, p4, p1);
    let d2 = cross(p3, p4, p2);
    let d3 = cross(p1, p2, p3);
    let d4 = cross(p1, p2, p4);
    if ((d1 > 0.0 && d2 < 0.0) || (d1 < 0.0 && d2 > 0.0))
        && ((d3 > 0.0 && d4 < 0.0) || (d3 < 0.0 && d4 > 0.0))
    {
        return true;
    }
    let epsilon = ON_EDGE_EPSILON;
    if d1.abs() <= epsilon && on_segment(p3, p4, p1) {
        return true;
    }
    if d2.abs() <= epsilon && on_segment(p3, p4, p2) {
        return true;
    }
    if d3.abs() <= epsilon && on_segment(p1, p2, p3) {
        return true;
    }
    if d4.abs() <= epsilon && on_segment(p1, p2, p4) {
        return true;
    }
    false
}

/// Minimum distance between segments `p1p2` and `p3p4`, 0 when they touch
/// (`_segment_distance`).
pub fn segment_distance(p1: Point, p2: Point, p3: Point, p4: Point) -> f64 {
    if segments_intersect(p1, p2, p3, p4) {
        return 0.0;
    }
    let mut best = point_segment_distance(p1, p3, p4);
    let second = point_segment_distance(p2, p3, p4);
    if second < best {
        best = second;
    }
    let third = point_segment_distance(p3, p1, p2);
    if third < best {
        best = third;
    }
    let fourth = point_segment_distance(p4, p1, p2);
    if fourth < best {
        best = fourth;
    }
    best
}

/// Even-odd containment, 「on the edge counts as inside」 (`point_in_polygon`).
///
/// A point within `1e-9` mil of any edge is inside. An empty polygon contains
/// nothing (the loop does not run), which is the same answer Python gives.
pub fn point_in_polygon(point: Point, polygon: &[Point]) -> bool {
    let count = polygon.len();
    let mut inside = false;
    for index in 0..count {
        let a = polygon[index];
        let b = polygon[(index + 1) % count];
        if point_segment_distance(point, a, b) <= ON_EDGE_EPSILON {
            return true;
        }
        if (a.y > point.y) != (b.y > point.y) {
            let x_at = a.x + (point.y - a.y) / (b.y - a.y) * (b.x - a.x);
            if point.x < x_at {
                inside = !inside;
            }
        }
    }
    inside
}

/// True when `point` is inside `shape`'s **solid** copper (`_point_in_solid`):
/// inside `rings[0]` and inside no void.
///
/// The box prefilter is a necessary condition, not an approximation: every ring
/// point lies inside its box, so a point outside the widened box is provably
/// outside the ring. The widening is `1e-9`, the tolerance `point_in_polygon`
/// uses for 「on the edge counts as inside」, so an on-edge point is never
/// rejected here. A ring with no points has no box: an empty outline holds no
/// copper, an empty void holds nothing to exclude.
pub fn point_in_solid(shape: &Shape, point: Point) -> bool {
    let Some(outer_box) = shape.ring_boxes.first().copied().flatten() else {
        return false;
    };
    if !(outer_box.min_x - ON_EDGE_EPSILON <= point.x
        && point.x <= outer_box.max_x + ON_EDGE_EPSILON
        && outer_box.min_y - ON_EDGE_EPSILON <= point.y
        && point.y <= outer_box.max_y + ON_EDGE_EPSILON)
    {
        return false;
    }
    if !point_in_polygon(point, &shape.rings[0]) {
        return false;
    }
    for index in 1..shape.rings.len() {
        let Some(void_box) = shape.ring_boxes[index] else {
            continue;
        };
        if !(void_box.min_x - ON_EDGE_EPSILON <= point.x
            && point.x <= void_box.max_x + ON_EDGE_EPSILON
            && void_box.min_y - ON_EDGE_EPSILON <= point.y
            && point.y <= void_box.max_y + ON_EDGE_EPSILON)
        {
            continue;
        }
        if point_in_polygon(point, &shape.rings[index]) {
            return false;
        }
    }
    true
}

/// Exact minimum centreline distance between two shapes' edge sets
/// (`_edge_distance`).
///
/// The formulation is Python's, line for line: one real pair is measured first
/// (the inner edge whose box is closest to the outer list's first edge, or the
/// first pair that already overlaps), then every outer edge sweeps the inner
/// edges sorted by `min_x` inside a window widened by `best` and by the inner
/// list's longest x-extent, exact-testing only pairs whose box gap can still
/// improve `best`. `best` only decreases, so the bound and the window stay valid
/// while the loop narrows them, and a `0.0` finding returns immediately.
///
/// An empty edge set on either side is Python's `min()` over an empty iterable —
/// no answer exists — and is refused rather than answered with `0.0` or `inf`.
pub fn edge_distance(a: &Shape, b: &Shape) -> Result<f64> {
    let (outer, inner) = if a.edges_sorted.len() <= b.edges_sorted.len() {
        (a, b)
    } else {
        (b, a)
    };
    let outer_edges = &outer.edges_sorted;
    let inner_edges = &inner.edges_sorted;
    if outer_edges.is_empty() || inner_edges.is_empty() {
        return Err(shape(
            "a shape has no edges, so the edge-to-edge minimum over an empty edge set \
             does not exist (Python raises ValueError here; no distance is invented)",
        ));
    }
    let count = inner_edges.len();
    let inner_xs = &inner.min_xs;
    let max_dx = inner.max_dx;

    let seed_edge = outer_edges[0];
    let ax0 = seed_edge.min_x;
    let ay0 = seed_edge.min_y;
    let ax1 = seed_edge.max_x;
    let ay1 = seed_edge.max_y;
    let mut seed = 0_usize;
    let mut seed_bound = f64::INFINITY;
    for (index, edge) in inner_edges.iter().enumerate() {
        let dx = axis_gap(ax0, ax1, edge.min_x, edge.max_x);
        let dy = axis_gap(ay0, ay1, edge.min_y, edge.max_y);
        if dx <= 0.0 && dy <= 0.0 {
            seed = index;
            break;
        }
        let bound = if dx > dy { dx } else { dy };
        if bound < seed_bound {
            seed_bound = bound;
            seed = index;
        }
    }
    let mut best = segment_distance(
        seed_edge.p1,
        seed_edge.p2,
        inner_edges[seed].p1,
        inner_edges[seed].p2,
    );
    if best <= 0.0 {
        return Ok(0.0);
    }

    let epsilon = SWEEP_EPSILON;
    for edge in outer_edges {
        let limit = edge.max_x + best + epsilon;
        let start = edge.min_x - best - max_dx - epsilon;
        // `bisect_left(inner_xs, start)`: the first inner edge that could reach
        // into the window, including one that starts left of it but is long.
        let mut index = inner_xs.partition_point(|min_x| *min_x < start);
        while index < count {
            let other = &inner_edges[index];
            if other.min_x > limit {
                break;
            }
            let dx = axis_gap(edge.min_x, edge.max_x, other.min_x, other.max_x);
            if dx < best {
                let dy = axis_gap(edge.min_y, edge.max_y, other.min_y, other.max_y);
                if dy < best {
                    let distance = segment_distance(edge.p1, edge.p2, other.p1, other.p2);
                    if distance < best {
                        best = distance;
                        if best <= 0.0 {
                            return Ok(0.0);
                        }
                    }
                }
            }
            index += 1;
        }
    }
    Ok(best)
}

/// Edge-to-edge distance between two capsules, 0 when they touch or overlap
/// (`_capsule_distance`).
///
/// Containment is decided first, on **solid** copper (outline minus voids) and on
/// the *other* shape's witness vertices: when `a` is the pour it is `b`'s body
/// that is tested against `a`'s polygon. Its meaning depends on the caller's
/// intent, exactly as in Python:
///
/// * `connectivity = true` — a shape inside another's solid is one piece of
///   copper with it (a real pour is solid copper around its own net's pads).
///   Answers `Some(0.0)`.
/// * `connectivity = false` — containment is **not measurable** for a clearance:
///   a foreign body inside a pour's outline is the documented blind spot, and
///   `None` (Python's `math.inf`) drops the pair from the minimum. Reporting 0.0
///   would manufacture a short; reporting the outline distance would over-state
///   the gap.
pub fn capsule_distance(a: &Shape, b: &Shape, connectivity: bool) -> Result<Option<f64>> {
    let contained = (a.is_pour && b.witness.iter().any(|point| point_in_solid(a, *point)))
        || (b.is_pour && a.witness.iter().any(|point| point_in_solid(b, *point)));
    if contained {
        return Ok(if connectivity { Some(0.0) } else { None });
    }
    let centreline = edge_distance(a, b)?;
    let body = centreline - a.radius - b.radius;
    Ok(Some(if body > 0.0 { body } else { 0.0 }))
}

/// True when two shapes share copper on a layer and their bodies meet
/// (`_touching`).
///
/// Cross-layer proximity never connects: shapes with no layer in common are
/// separate islands, and it is a via — a multi-layer capsule — that joins the
/// pours flanking it, not the two pours.
pub fn touching(a: &Shape, b: &Shape) -> Result<bool> {
    if a.layers.is_disjoint(&b.layers) {
        return Ok(false);
    }
    match capsule_distance(a, b, true)? {
        Some(distance) => Ok(distance <= TOUCH_EPSILON),
        None => Ok(false),
    }
}

/// True when a positive box gap proves the bodies are apart (`pour_connectivity`'s
/// coarse reject, which `_touching` does not repeat).
pub fn proven_separated(a: &Shape, b: &Shape) -> bool {
    match (a.bbox, b.bbox) {
        (Some(left), Some(right)) => left.distance(right) > TOUCH_EPSILON,
        // A shape with no ring has no box and no copper: the reject cannot speak.
        _ => false,
    }
}

/// The closest capsule pair across two index lists (`_best_pair`).
///
/// Returns `(distance, index_a, index_b)` with document indices, or `None` when
/// either list is empty or **every** pair came back unmeasurable. The box gap is a
/// lower bound on the edge gap, so a pair whose boxes are already at least `best`
/// apart cannot improve it and is skipped; a pair whose exact distance merely
/// **ties** `best` is skipped too, which is what makes the first pair in iteration
/// order the one whose identity is published. `same_layer_only` keeps pairs sharing
/// a layer; `ignore_within_component` drops pairs of two pads of one placement
/// (equal, non-empty `component`), and a pair involving a track, a via or a pour
/// is always kept because those carry no component.
pub fn best_pair(
    shapes: &[Shape],
    a_indices: &[usize],
    b_indices: &[usize],
    same_layer_only: bool,
    ignore_within_component: bool,
) -> Result<Option<(f64, usize, usize)>> {
    if a_indices.is_empty() || b_indices.is_empty() {
        return Ok(None);
    }
    let mut best = f64::INFINITY;
    let mut best_identity: Option<(usize, usize)> = None;
    for &a_index in a_indices {
        let sa = &shapes[a_index];
        for &b_index in b_indices {
            let sb = &shapes[b_index];
            if same_layer_only && sa.layers.is_disjoint(&sb.layers) {
                continue;
            }
            if ignore_within_component && !sa.component.is_empty() && sa.component == sb.component {
                continue;
            }
            let (Some(a_box), Some(b_box)) = (sa.bbox, sb.bbox) else {
                continue;
            };
            if a_box.distance(b_box) >= best {
                continue;
            }
            let Some(distance) = capsule_distance(sa, sb, false)? else {
                continue;
            };
            if distance < best {
                best = distance;
                best_identity = Some((a_index, b_index));
            }
        }
    }
    Ok(best_identity.map(|(a_index, b_index)| (best, a_index, b_index)))
}

// ---------------------------------------------------------------------------
// the document
// ---------------------------------------------------------------------------

/// One parsed clearance query: two index lists and the two filters.
#[derive(Clone, Debug)]
pub(crate) struct ClearanceQuery {
    pub(crate) query_id: String,
    pub(crate) a: Vec<usize>,
    pub(crate) b: Vec<usize>,
    pub(crate) same_layer_only: bool,
    pub(crate) ignore_within_component: bool,
}

/// One parsed connectivity query: the shapes whose pairs are asked about.
#[derive(Clone, Debug)]
struct ConnectivityQuery {
    query_id: String,
    shapes: Vec<usize>,
}

/// The candidate-pair count a document asks for, before any of it is measured.
///
/// `clearances` is one `(len(a), len(b))` per clearance query and `connectivities`
/// one `n` per connectivity query; the answer is the sum of `len(a)·len(b)` and
/// `n(n-1)/2`. Kept as `u128` so a stated count cannot overflow into a small
/// number and slip under [`MAX_INTERNAL_PAIRS`].
pub fn internal_pair_budget(clearances: &[(usize, usize)], connectivities: &[usize]) -> u128 {
    let mut total: u128 = 0;
    for &(left, right) in clearances {
        total += left as u128 * right as u128;
    }
    for &count in connectivities {
        let count = count as u128;
        total += count * (count.saturating_sub(1)) / 2;
    }
    total
}

pub(crate) fn object<'a>(value: &'a Value, where_: &str) -> Result<&'a Map<String, Value>> {
    value.as_object().ok_or_else(|| {
        shape(format!(
            "{where_} is a JSON object, got {}",
            type_name(value)
        ))
    })
}

pub(crate) fn only_fields(
    object: &Map<String, Value>,
    allowed: &[&str],
    where_: &str,
) -> Result<()> {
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

pub(crate) fn required<'a>(
    object: &'a Map<String, Value>,
    key: &str,
    where_: &str,
) -> Result<&'a Value> {
    object
        .get(key)
        .ok_or_else(|| shape(format!("{where_} is missing the required field {key:?}")))
}

/// One finite JSON number field; a boolean is not a number.
pub(crate) fn number_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<f64> {
    let value = required(object, key, where_)?;
    match value.as_f64() {
        Some(number) if number.is_finite() => Ok(number),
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

pub(crate) fn bool_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<bool> {
    let value = required(object, key, where_)?;
    value.as_bool().ok_or_else(|| {
        shape(format!(
            "{where_}.{key} must be a boolean, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))
    })
}

pub(crate) fn string_field(object: &Map<String, Value>, key: &str, where_: &str) -> Result<String> {
    let value = required(object, key, where_)?;
    value.as_str().map(str::to_owned).ok_or_else(|| {
        shape(format!(
            "{where_}.{key} must be a JSON string, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))
    })
}

pub(crate) fn query_id(object: &Map<String, Value>, where_: &str) -> Result<String> {
    let value = required(object, "queryId", where_)?;
    let text = value
        .as_str()
        .filter(|text| !text.is_empty())
        .ok_or_else(|| shape(format!("{where_} states a non-empty string queryId")))?;
    Ok(text.to_owned())
}

/// One shape's rings: `[[[x, y], …], …]`, outline first, voids after.
fn rings_field(object: &Map<String, Value>, where_: &str) -> Result<Vec<Vec<Point>>> {
    let value = required(object, "rings", where_)?;
    let rings = value.as_array().ok_or_else(|| {
        shape(format!(
            "{where_}.rings must be an array of point rings, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))
    })?;
    let mut parsed = Vec::with_capacity(rings.len());
    for (ring_index, ring) in rings.iter().enumerate() {
        let ring_where = format!("{where_}.rings[{ring_index}]");
        let points = ring.as_array().ok_or_else(|| {
            shape(format!(
                "{ring_where} must be an array of [x, y] points, got {} ({})",
                canonical_hint(ring),
                type_name(ring)
            ))
        })?;
        let mut parsed_points = Vec::with_capacity(points.len());
        for (point_index, point) in points.iter().enumerate() {
            let point_where = format!("{ring_where}[{point_index}]");
            let coordinates = point
                .as_array()
                .filter(|pair| pair.len() == 2)
                .ok_or_else(|| {
                    shape(format!(
                        "{point_where} must be a two-element [x, y] array, got {}",
                        canonical_hint(point)
                    ))
                })?;
            let mut values = [0.0_f64; 2];
            for (axis, coordinate) in coordinates.iter().enumerate() {
                let axis_name = if axis == 0 { "x" } else { "y" };
                values[axis] = match coordinate.as_f64() {
                    Some(number) if number.is_finite() => number,
                    _ => {
                        return Err(shape(format!(
                            "{point_where}.{axis_name} must be a finite JSON number, got {}",
                            canonical_hint(coordinate)
                        )));
                    }
                };
            }
            parsed_points.push(Point::new(values[0], values[1]));
        }
        parsed.push(parsed_points);
    }
    Ok(parsed)
}

const SHAPE_FIELDS: [&str; 5] = ["radius", "layers", "component", "isPour", "rings"];
const CLEARANCE_FIELDS: [&str; 5] = [
    "queryId",
    "a",
    "b",
    "sameLayerOnly",
    "ignoreWithinComponent",
];
const CONNECTIVITY_FIELDS: [&str; 2] = ["queryId", "shapes"];
const ROOT_FIELDS: [&str; 5] = ["schema", "name", "shapes", "clearances", "connectivities"];

fn index_list(
    object: &Map<String, Value>,
    key: &str,
    where_: &str,
    shape_count: usize,
) -> Result<Vec<usize>> {
    let value = required(object, key, where_)?;
    let items = value.as_array().ok_or_else(|| {
        shape(format!(
            "{where_}.{key} must be an array of shape indices, got {} ({})",
            canonical_hint(value),
            type_name(value)
        ))
    })?;
    let mut indices = Vec::with_capacity(items.len());
    for (position, item) in items.iter().enumerate() {
        let number = match item.as_f64() {
            Some(number) if number.is_finite() => number,
            _ => {
                return Err(shape(format!(
                    "{where_}.{key}[{position}] must be a shape index, got {}",
                    canonical_hint(item)
                )));
            }
        };
        if number.fract() != 0.0 || number < 0.0 || number.abs() > 9_007_199_254_740_992.0 {
            return Err(shape(format!(
                "{where_}.{key}[{position}] must be a non-negative integer shape index, got {}",
                canonical_hint(item)
            )));
        }
        let index = number as usize;
        if index >= shape_count {
            return Err(shape(format!(
                "{where_}.{key}[{position}] is shape index {index}, but the document states \
                 {shape_count} shapes"
            )));
        }
        indices.push(index);
    }
    Ok(indices)
}

pub(crate) fn shape_from_value(value: &Value, index: usize) -> Result<Shape> {
    let where_ = format!("shapes[{index}]");
    let fields = object(value, &where_)?;
    only_fields(fields, &SHAPE_FIELDS, &where_)?;
    let radius = number_field(fields, "radius", &where_)?;
    let layers_value = required(fields, "layers", &where_)?;
    let layers_array = layers_value.as_array().ok_or_else(|| {
        shape(format!(
            "{where_}.layers must be an array of layer ids, got {} ({})",
            canonical_hint(layers_value),
            type_name(layers_value)
        ))
    })?;
    let mut layers: HashSet<i64> = HashSet::with_capacity(layers_array.len());
    for (position, item) in layers_array.iter().enumerate() {
        let number = match item.as_f64() {
            Some(number) if number.is_finite() => number,
            _ => {
                return Err(shape(format!(
                    "{where_}.layers[{position}] must be a layer id, got {}",
                    canonical_hint(item)
                )));
            }
        };
        if number.fract() != 0.0 || number.abs() > 9_007_199_254_740_992.0 {
            return Err(shape(format!(
                "{where_}.layers[{position}] must be an integer layer id, got {}",
                canonical_hint(item)
            )));
        }
        // A set, as Python's `set[int]`: a repeated id is the same layer.
        layers.insert(number as i64);
    }
    let component = string_field(fields, "component", &where_)?;
    let is_pour = bool_field(fields, "isPour", &where_)?;
    let rings = rings_field(fields, &where_)?;
    Ok(Shape::new(rings, radius, layers, component, is_pour))
}

pub(crate) fn clearance_from_value(
    value: &Value,
    index: usize,
    shape_count: usize,
    seen: &mut Vec<String>,
) -> Result<ClearanceQuery> {
    let where_ = format!("clearances[{index}]");
    let fields = object(value, &where_)?;
    only_fields(fields, &CLEARANCE_FIELDS, &where_)?;
    let query_id = query_id(fields, &where_)?;
    if seen.contains(&query_id) {
        return Err(shape(format!(
            "{where_}.queryId {query_id:?} repeats an earlier queryId in this document; \
             queryId is case-sensitive and must be unique"
        )));
    }
    seen.push(query_id.clone());
    Ok(ClearanceQuery {
        query_id,
        a: index_list(fields, "a", &where_, shape_count)?,
        b: index_list(fields, "b", &where_, shape_count)?,
        same_layer_only: bool_field(fields, "sameLayerOnly", &where_)?,
        ignore_within_component: bool_field(fields, "ignoreWithinComponent", &where_)?,
    })
}

fn connectivity_from_value(
    value: &Value,
    index: usize,
    shape_count: usize,
    seen: &mut Vec<String>,
) -> Result<ConnectivityQuery> {
    let where_ = format!("connectivities[{index}]");
    let fields = object(value, &where_)?;
    only_fields(fields, &CONNECTIVITY_FIELDS, &where_)?;
    let query_id = query_id(fields, &where_)?;
    if seen.contains(&query_id) {
        return Err(shape(format!(
            "{where_}.queryId {query_id:?} repeats an earlier queryId in this document; \
             queryId is case-sensitive and must be unique"
        )));
    }
    seen.push(query_id.clone());
    Ok(ConnectivityQuery {
        query_id,
        shapes: index_list(fields, "shapes", &where_, shape_count)?,
    })
}

/// Flatten the parsed queries into answer rows.
///
/// Clearance rows carry the closest pair's document indices and its capsule gap,
/// all three `null` when the query has no measurable pair. Connectivity rows carry
/// every touching pair of the query's own shape list, in the double loop's order;
/// the coarse box reject `pour_connectivity` performs first is applied here too,
/// because a positive box gap proves the bodies are apart and `_touching` answers
/// `false` for those pairs regardless.
fn project_queries(
    shapes: &[Shape],
    clearances: &[ClearanceQuery],
    connectivities: &[ConnectivityQuery],
) -> Result<(Vec<Value>, Vec<Value>)> {
    let mut clearance_rows = Vec::with_capacity(clearances.len());
    for query in clearances {
        let pair = best_pair(
            shapes,
            &query.a,
            &query.b,
            query.same_layer_only,
            query.ignore_within_component,
        )
        .map_err(|error| {
            shape(format!(
                "clearance {:?} asks for a measurement that does not exist: {error}",
                query.query_id
            ))
        })?;
        clearance_rows.push(match pair {
            Some((distance, a_index, b_index)) => json!({
                "queryId": query.query_id,
                "a": a_index,
                "b": b_index,
                "distance": distance,
            }),
            None => json!({
                "queryId": query.query_id,
                "a": Value::Null,
                "b": Value::Null,
                "distance": Value::Null,
            }),
        });
    }
    let mut connectivity_rows = Vec::with_capacity(connectivities.len());
    for query in connectivities {
        let mut touching_pairs: Vec<Value> = Vec::new();
        let count = query.shapes.len();
        for i in 0..count {
            let si = &shapes[query.shapes[i]];
            for j in (i + 1)..count {
                let sj = &shapes[query.shapes[j]];
                if proven_separated(si, sj) {
                    continue;
                }
                if touching(si, sj).map_err(|error| {
                    shape(format!(
                        "connectivity {:?} asks for a measurement that does not exist: {error}",
                        query.query_id
                    ))
                })? {
                    touching_pairs.push(json!([query.shapes[i], query.shapes[j]]));
                }
            }
        }
        connectivity_rows.push(json!({
            "queryId": query.query_id,
            "touching": touching_pairs,
        }));
    }
    Ok((clearance_rows, connectivity_rows))
}

/// Project one parsed `boardwise.review-geometry/1` document.
pub fn project_document(payload: &Value) -> Result<Value> {
    let root = object(payload, "a review-geometry document")?;
    only_fields(root, &ROOT_FIELDS, "a review-geometry document")?;
    match root.get("schema") {
        Some(Value::String(tag)) if tag == GEOMETRY_SCHEMA => {}
        other => {
            return Err(shape(format!(
                "unsupported review-geometry schema: {}",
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
        return Err(shape("a review-geometry document states a non-empty name"));
    }
    let shapes_value = root
        .get("shapes")
        .and_then(Value::as_array)
        .ok_or_else(|| shape("a review-geometry document states a shapes array"))?;
    let clearances_value = root
        .get("clearances")
        .and_then(Value::as_array)
        .ok_or_else(|| shape("a review-geometry document states a clearances array"))?;
    let connectivities_value = root
        .get("connectivities")
        .and_then(Value::as_array)
        .ok_or_else(|| shape("a review-geometry document states a connectivities array"))?;

    // The query cap first: no query is parsed and no shape is derived for a
    // document that may not be answered at all. Empty arrays are legal (an empty
    // answer), so this is a ceiling and not a floor.
    let query_count = clearances_value.len() + connectivities_value.len();
    if query_count > GEOMETRY_QUERY_LIMIT {
        return Err(shape(format!(
            "a review-geometry document states {query_count} output queries \
             (clearances + connectivities), over the {GEOMETRY_QUERY_LIMIT} query limit"
        )));
    }

    let mut shapes = Vec::with_capacity(shapes_value.len());
    for (index, value) in shapes_value.iter().enumerate() {
        shapes.push(shape_from_value(value, index)?);
    }

    let mut seen: Vec<String> = Vec::with_capacity(query_count);
    let mut clearances = Vec::with_capacity(clearances_value.len());
    for (index, value) in clearances_value.iter().enumerate() {
        clearances.push(clearance_from_value(value, index, shapes.len(), &mut seen)?);
    }
    let mut connectivities = Vec::with_capacity(connectivities_value.len());
    for (index, value) in connectivities_value.iter().enumerate() {
        connectivities.push(connectivity_from_value(
            value,
            index,
            shapes.len(),
            &mut seen,
        )?);
    }

    // The candidate-pair budget, refused before the first pair is measured.
    let budget = internal_pair_budget(
        &clearances
            .iter()
            .map(|query| (query.a.len(), query.b.len()))
            .collect::<Vec<_>>(),
        &connectivities
            .iter()
            .map(|query| query.shapes.len())
            .collect::<Vec<_>>(),
    );
    if budget > MAX_INTERNAL_PAIRS {
        return Err(shape(format!(
            "a review-geometry document asks to measure {budget} candidate pairs \
             (clearances' len(a)·len(b) plus connectivities' n(n-1)/2), over the \
             {MAX_INTERNAL_PAIRS} pair limit"
        )));
    }

    let (clearance_rows, connectivity_rows) =
        project_queries(&shapes, &clearances, &connectivities)?;
    Ok(json!({
        "schema": GEOMETRY_SCHEMA,
        "clearances": clearance_rows,
        "connectivities": connectivity_rows,
    }))
}

/// Project one **stdin document** with no schema file, case book or repository
/// root: the production entry point.
///
/// `input` is the raw body the command read, capped at
/// [`GEOMETRY_INPUT_LIMIT_BYTES`] so an oversized body is refused by name rather
/// than parsed or truncated. Everything after the parse is [`project_document`], so
/// the two entry points cannot answer differently; the document-level schema gate
/// is the tag inside the body on purpose, because a production process is not
/// promised a checkout and a sentinel file may not decide what a gap means.
pub fn project_json(input: &[u8]) -> Result<Value> {
    if input.len() > GEOMETRY_INPUT_LIMIT_BYTES {
        return Err(shape(format!(
            "review-geometry input is {} bytes, over the {GEOMETRY_INPUT_LIMIT_BYTES} byte limit",
            input.len()
        )));
    }
    let payload: Value = serde_json::from_slice(input)?;
    crate::review_math::require_finite_at(&payload, "$", "review-geometry")?;
    project_document(&payload)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn layers(ids: &[i64]) -> HashSet<i64> {
        ids.iter().copied().collect()
    }

    fn ring(points: &[(f64, f64)]) -> Vec<Point> {
        points.iter().map(|(x, y)| Point::new(*x, *y)).collect()
    }

    fn square(min_x: f64, min_y: f64, size: f64) -> Vec<Point> {
        ring(&[
            (min_x, min_y),
            (min_x + size, min_y),
            (min_x + size, min_y + size),
            (min_x, min_y + size),
        ])
    }

    fn disc(x: f64, y: f64) -> Vec<Point> {
        vec![Point::new(x, y)]
    }

    fn shape(rings: Vec<Vec<Point>>, radius: f64) -> Shape {
        Shape::new(rings, radius, layers(&[1]), String::new(), false)
    }

    fn pour(rings: Vec<Vec<Point>>) -> Shape {
        Shape::new(rings, 0.0, layers(&[1]), String::new(), true)
    }

    fn document(shapes: &str, clearances: &str, connectivities: &str) -> Value {
        serde_json::from_str(&format!(
            r#"{{"schema":"boardwise.review-geometry/1","name":"probe",
                 "shapes":[{shapes}],"clearances":[{clearances}],
                 "connectivities":[{connectivities}]}}"#
        ))
        .expect("the probe document parses")
    }

    fn refusal(document: &Value) -> String {
        project_document(document)
            .expect_err("the document is refused")
            .to_string()
    }

    const SQUARE_AT_ORIGIN: &str = r#"{"radius":0.0,"layers":[1],"component":"","isPour":false,
        "rings":[[[0.0,0.0],[10.0,0.0],[10.0,10.0],[0.0,10.0]]]}"#;
    const SQUARE_FIVE_AWAY: &str = r#"{"radius":0.0,"layers":[1],"component":"","isPour":false,
        "rings":[[[15.0,0.0],[25.0,0.0],[25.0,10.0],[15.0,10.0]]]}"#;

    // -- the primitives ----------------------------------------------------

    #[test]
    fn point_segment_distance_guards_its_degenerate_edge() {
        let a = Point::new(1.0, 1.0);
        assert_eq!(point_segment_distance(Point::new(4.0, 5.0), a, a), 5.0);
        // An edge a hundredth of a nanomil long is a point: the squared length is
        // under the 1e-18 guard, so the answer is the distance to `a`, never a
        // division by an underflowed zero.
        let hair = Point::new(1.0 + 1e-11, 1.0);
        assert!((point_segment_distance(Point::new(4.0, 5.0), a, hair) - 5.0).abs() <= 1e-9);
    }

    #[test]
    fn crossing_and_touching_segments_measure_zero() {
        let left = Point::new(0.0, 0.0);
        let right = Point::new(10.0, 10.0);
        let other_left = Point::new(0.0, 10.0);
        let other_right = Point::new(10.0, 0.0);
        assert_eq!(
            segment_distance(left, right, other_left, other_right),
            0.0,
            "a crossing measures zero"
        );
        assert_eq!(
            segment_distance(left, right, Point::new(10.0, 10.0), Point::new(20.0, 10.0)),
            0.0,
            "a shared endpoint measures zero"
        );
        let a = shape(vec![ring(&[(0.0, 0.0), (10.0, 10.0)])], 0.0);
        let b = shape(vec![ring(&[(0.0, 10.0), (10.0, 0.0)])], 0.0);
        assert_eq!(capsule_distance(&a, &b, false).unwrap(), Some(0.0));
    }

    #[test]
    fn point_in_polygon_counts_an_on_edge_point_as_inside() {
        let outline = square(0.0, 0.0, 10.0);
        assert!(point_in_polygon(Point::new(5.0, 5.0), &outline));
        assert!(point_in_polygon(Point::new(10.0, 5.0), &outline));
        assert!(!point_in_polygon(Point::new(10.001, 5.0), &outline));
        assert!(!point_in_polygon(Point::new(5.0, 5.0), &[]));
    }

    // -- capsule distance --------------------------------------------------

    #[test]
    fn a_square_gap_is_the_edge_to_edge_distance() {
        let a = shape(vec![square(0.0, 0.0, 10.0)], 0.0);
        let b = shape(vec![square(15.0, 0.0, 10.0)], 0.0);
        assert_eq!(capsule_distance(&a, &b, false).unwrap(), Some(5.0));
        // The answer is symmetric whichever list the sweep scans.
        assert_eq!(capsule_distance(&b, &a, false).unwrap(), Some(5.0));
    }

    #[test]
    fn the_axis_gap_is_a_max_so_the_prune_stays_a_lower_bound() {
        assert_eq!(axis_gap(0.0, 10.0, 20.0, 30.0), 10.0);
        assert_eq!(axis_gap(20.0, 30.0, 0.0, 10.0), 10.0);
        // Overlapping intervals: negative, and by the overlap's size.
        assert_eq!(axis_gap(0.0, 10.0, 5.0, 15.0), -5.0);
        assert_eq!(axis_gap(0.0, 10.0, 10.0, 20.0), 0.0);
        // The **larger** of the two one-sided gaps wins. `min` would answer
        // -110 here, which is not a lower bound on anything the segments can
        // measure — it would let the sweep skip a pair it must test.
        assert_eq!(axis_gap(0.0, 10.0, -100.0, -90.0), 90.0);
        // The same reading through a box pair: `max` on each axis, floored at 0.
        let left = BBox {
            min_x: 0.0,
            min_y: 0.0,
            max_x: 10.0,
            max_y: 10.0,
        };
        let right = BBox {
            min_x: 20.0,
            min_y: -100.0,
            max_x: 30.0,
            max_y: -90.0,
        };
        assert_eq!(left.distance(right), python_hypot(10.0, 90.0));
    }

    #[test]
    fn a_disc_is_one_point_and_its_radius() {
        let a = shape(vec![disc(0.0, 0.0)], 1.0);
        let b = shape(vec![disc(5.0, 0.0)], 2.0);
        assert_eq!(capsule_distance(&a, &b, false).unwrap(), Some(2.0));
        let overlapping = shape(vec![disc(2.0, 0.0)], 2.0);
        assert_eq!(
            capsule_distance(&a, &overlapping, false).unwrap(),
            Some(0.0)
        );
    }

    #[test]
    fn a_stadium_is_a_segment_dilated_by_its_half_width() {
        let a = shape(vec![ring(&[(0.0, 0.0), (10.0, 0.0)])], 1.0);
        let b = shape(vec![ring(&[(0.0, 5.0), (10.0, 5.0)])], 1.0);
        assert_eq!(capsule_distance(&a, &b, false).unwrap(), Some(3.0));
    }

    #[test]
    fn a_bbox_is_the_capsules_own_box_not_the_centrelines() {
        let track = shape(vec![ring(&[(0.0, 0.0), (10.0, 0.0)])], 2.0);
        let box_ = track.bbox.expect("a track has a box");
        assert_eq!(
            (box_.min_x, box_.min_y, box_.max_x, box_.max_y),
            (-2.0, -2.0, 12.0, 2.0)
        );
        // Two 10-wide tracks 10 mil apart centre-to-centre touch: a raw vertex
        // box would have published a 10 mil gap for touching copper (162a).
        let left = shape(vec![ring(&[(0.0, 0.0), (0.0, 10.0)])], 5.0);
        let right = shape(vec![ring(&[(10.0, 0.0), (10.0, 10.0)])], 5.0);
        assert_eq!(capsule_distance(&left, &right, false).unwrap(), Some(0.0));
    }

    #[test]
    fn a_void_is_a_hole_in_the_copper_and_its_edge_is_the_measurement() {
        let copper = pour(vec![square(0.0, 0.0, 100.0), square(40.0, 40.0, 20.0)]);
        assert!(point_in_solid(&copper, Point::new(10.0, 10.0)));
        assert!(!point_in_solid(&copper, Point::new(50.0, 50.0)));
        assert!(!point_in_solid(&copper, Point::new(200.0, 200.0)));
        // A body in the void is an ordinary measurable pair: 10 mil to the void
        // edge, minus the pad's own half width.
        let pad = shape(vec![disc(50.0, 50.0)], 1.0);
        assert_eq!(capsule_distance(&copper, &pad, false).unwrap(), Some(9.0));
    }

    #[test]
    fn a_body_in_solid_copper_is_unmeasurable_or_joined() {
        let copper = pour(vec![square(0.0, 0.0, 100.0), square(40.0, 40.0, 20.0)]);
        let pad = shape(vec![disc(10.0, 10.0)], 1.0);
        // For a clearance containment is the documented blind spot: null, never
        // 0.0 (a manufactured short) and never the outline distance.
        assert_eq!(capsule_distance(&copper, &pad, false).unwrap(), None);
        // For connectivity the same containment is one piece of copper.
        assert_eq!(capsule_distance(&copper, &pad, true).unwrap(), Some(0.0));
        assert!(touching(&copper, &pad).unwrap());
    }

    #[test]
    fn an_empty_edge_set_refuses_instead_of_inventing_a_distance() {
        let solid = shape(vec![square(0.0, 0.0, 10.0)], 0.0);
        let no_rings = shape(vec![], 0.0);
        let empty_ring = shape(vec![vec![]], 0.0);
        for empty in [&no_rings, &empty_ring] {
            for connectivity in [false, true] {
                let message = capsule_distance(empty, &solid, connectivity)
                    .expect_err("no edges, no answer")
                    .to_string();
                assert!(message.contains("no edges"), "{message}");
                assert!(message.contains("does not exist"), "{message}");
            }
        }
        assert!(no_rings.witness.is_empty() && empty_ring.witness.is_empty());
        assert!(no_rings.bbox.is_none() && empty_ring.ring_boxes[0].is_none());
    }

    // -- best pair ---------------------------------------------------------

    #[test]
    fn an_equidistant_pair_keeps_the_first_in_iteration_order() {
        let centre = shape(vec![disc(0.0, 0.0)], 0.0);
        let up = shape(vec![disc(0.0, 10.0)], 0.0);
        let down = shape(vec![disc(0.0, -10.0)], 0.0);
        let shapes = vec![centre, up, down];
        assert_eq!(
            best_pair(&shapes, &[0], &[1, 2], false, false).unwrap(),
            Some((10.0, 0, 1))
        );
        // The same two candidates in the other order publish the other identity:
        // the `>= best` coarse reject and the strict `<` are what make this so.
        assert_eq!(
            best_pair(&shapes, &[0], &[2, 1], false, false).unwrap(),
            Some((10.0, 0, 2))
        );
    }

    #[test]
    fn ignore_within_component_drops_only_a_shared_placement() {
        let pad = Shape::new(
            vec![disc(0.0, 0.0)],
            0.0,
            layers(&[1]),
            "U1".to_owned(),
            false,
        );
        let other_pad = Shape::new(
            vec![disc(2.0, 0.0)],
            0.0,
            layers(&[1]),
            "U1".to_owned(),
            false,
        );
        let track = shape(vec![ring(&[(0.0, 5.0), (10.0, 5.0)])], 0.0);
        let shapes = vec![pad, other_pad, track];
        assert_eq!(
            best_pair(&shapes, &[0], &[1], false, false).unwrap(),
            Some((2.0, 0, 1))
        );
        assert_eq!(best_pair(&shapes, &[0], &[1], false, true).unwrap(), None);
        // A pair involving a shape with no component is routable and stays.
        assert_eq!(
            best_pair(&shapes, &[0], &[2], false, true).unwrap(),
            Some((5.0, 0, 2))
        );
    }

    #[test]
    fn cross_layer_pairs_measure_in_plan_view_and_never_connect() {
        let top = shape(vec![square(0.0, 0.0, 10.0)], 0.0);
        let bottom = Shape::new(
            vec![square(5.0, 5.0, 10.0)],
            0.0,
            layers(&[2]),
            String::new(),
            false,
        );
        // The projection of two crossing bodies is 0, and it is not a short.
        assert_eq!(capsule_distance(&top, &bottom, false).unwrap(), Some(0.0));
        assert!(!touching(&top, &bottom).unwrap());
        let shapes = vec![top, bottom];
        assert_eq!(best_pair(&shapes, &[0], &[1], true, false).unwrap(), None);
        assert_eq!(
            best_pair(&shapes, &[0], &[1], false, false).unwrap(),
            Some((0.0, 0, 1))
        );
    }

    // -- the document ------------------------------------------------------

    #[test]
    fn the_document_projects_one_row_per_query_in_query_order() {
        let projection = project_document(&document(
            &format!("{SQUARE_AT_ORIGIN},{SQUARE_FIVE_AWAY}"),
            r#"{"queryId":"c0","a":[0],"b":[1],"sameLayerOnly":true,
                "ignoreWithinComponent":false}"#,
            r#"{"queryId":"u0","shapes":[0,1]}"#,
        ))
        .expect("the document is answered");
        assert_eq!(projection["schema"], GEOMETRY_SCHEMA);
        let root = projection.as_object().expect("the projection is an object");
        let keys: HashSet<&str> = root.keys().map(String::as_str).collect();
        assert_eq!(
            keys,
            HashSet::from(["schema", "clearances", "connectivities"]),
            "the projection root is closed"
        );
        assert_eq!(
            projection["clearances"],
            json!([{"queryId": "c0", "a": 0, "b": 1, "distance": 5.0}])
        );
        assert_eq!(
            projection["connectivities"],
            json!([{"queryId": "u0", "touching": []}])
        );
    }

    #[test]
    fn an_empty_document_projects_two_empty_arrays() {
        let projection = project_document(&document("", "", "")).expect("the document is answered");
        assert!(projection["clearances"].as_array().unwrap().is_empty());
        assert!(projection["connectivities"].as_array().unwrap().is_empty());
    }

    #[test]
    fn a_clearance_with_no_measurable_pair_answers_three_nulls() {
        let copper = r#"{"radius":0.0,"layers":[1],"component":"","isPour":true,
            "rings":[[[0.0,0.0],[100.0,0.0],[100.0,100.0],[0.0,100.0]],
                     [[40.0,40.0],[60.0,40.0],[60.0,60.0],[40.0,60.0]]]}"#;
        let pad = r#"{"radius":1.0,"layers":[1],"component":"U1","isPour":false,
            "rings":[[[10.0,10.0]]]}"#;
        let projection = project_document(&document(
            &format!("{copper},{pad}"),
            r#"{"queryId":"inside","a":[1],"b":[0],"sameLayerOnly":false,
                "ignoreWithinComponent":false},
               {"queryId":"nothing-to-measure","a":[],"b":[0],"sameLayerOnly":false,
                "ignoreWithinComponent":false}"#,
            "",
        ))
        .expect("the document is answered");
        assert_eq!(
            projection["clearances"],
            json!([
                {"queryId": "inside", "a": null, "b": null, "distance": null},
                {"queryId": "nothing-to-measure", "a": null, "b": null, "distance": null}
            ])
        );
    }

    #[test]
    fn connectivity_pairs_carry_the_document_indices_the_query_named() {
        // Shapes 0 and 2 overlap; the query lists them as [2, 0], so the pair is
        // reported as the document indices it named, in double-loop order.
        let projection = project_document(&document(
            &format!(
                "{SQUARE_AT_ORIGIN},{SQUARE_FIVE_AWAY},\
                 {{\"radius\":0.0,\"layers\":[1],\"component\":\"\",\"isPour\":false,\
                   \"rings\":[[[5.0,5.0],[15.0,5.0],[15.0,15.0],[5.0,15.0]]]}}"
            ),
            "",
            r#"{"queryId":"u0","shapes":[2,0]}"#,
        ))
        .expect("the document is answered");
        assert_eq!(
            projection["connectivities"],
            json!([{"queryId": "u0", "touching": [[2, 0]]}])
        );
    }

    #[test]
    fn the_query_cap_refuses_4097_before_projecting() {
        let rows = |count: usize| {
            (0..count)
                .map(|index| {
                    format!(
                        r#"{{"queryId":"c{index}","a":[],"b":[],"sameLayerOnly":false,
                            "ignoreWithinComponent":false}}"#
                    )
                })
                .collect::<Vec<_>>()
                .join(",")
        };
        let answered = project_document(&document("", &rows(GEOMETRY_QUERY_LIMIT), ""))
            .expect("4096 queries are answered");
        assert_eq!(
            answered["clearances"].as_array().unwrap().len(),
            GEOMETRY_QUERY_LIMIT
        );
        let message = refusal(&document("", &rows(GEOMETRY_QUERY_LIMIT + 1), ""));
        assert!(message.contains("4097"), "{message}");
        assert!(message.contains("4096"), "{message}");
    }

    #[test]
    fn the_pair_budget_is_refused_before_the_first_pair() {
        // The arithmetic itself, on both sides of the line.
        assert_eq!(internal_pair_budget(&[(4000, 4000)], &[]), 16_000_000);
        assert_eq!(internal_pair_budget(&[(4001, 4001)], &[]), 16_008_001);
        assert_eq!(internal_pair_budget(&[(2, 3)], &[4]), 6 + 6);
        // A document that states 4001 x 4001 candidates is refused and the
        // refusal names the count: nothing was measured, so no sixteen million
        // pairs were ever walked to find out.
        let shapes = vec![
            r#"{"radius":0.0,"layers":[1],"component":"","isPour":false,
               "rings":[[[0.0,0.0]]]}"#;
            4001
        ]
        .join(",");
        let indices: Vec<String> = (0..4001).map(|index| index.to_string()).collect();
        let indices = indices.join(",");
        let message = refusal(&document(
            &shapes,
            &format!(
                r#"{{"queryId":"c0","a":[{indices}],"b":[{indices}],"sameLayerOnly":false,
                    "ignoreWithinComponent":false}}"#
            ),
            "",
        ));
        assert!(message.contains("16008001"), "{message}");
        assert!(message.contains("16000000"), "{message}");
    }

    #[test]
    fn a_connectivity_document_over_the_budget_is_refused_too() {
        // n(n-1)/2 crosses the line at n = 5658 (16 003 653); 5657 asks
        // 15 998 996 and is under it.
        assert!(internal_pair_budget(&[], &[5658]) > MAX_INTERNAL_PAIRS);
        assert!(internal_pair_budget(&[], &[5657]) <= MAX_INTERNAL_PAIRS);
        let shapes = vec![
            r#"{"radius":0.0,"layers":[1],"component":"","isPour":false,
               "rings":[[[0.0,0.0]]]}"#;
            5658
        ]
        .join(",");
        let indices: Vec<String> = (0..5658).map(|index| index.to_string()).collect();
        let message = refusal(&document(
            &shapes,
            "",
            &format!(r#"{{"queryId":"u0","shapes":[{}]}}"#, indices.join(",")),
        ));
        assert!(message.contains("16003653"), "{message}");
    }

    #[test]
    fn refusals_name_the_field_they_are_about() {
        let shape_rows = |shapes: &str| document(shapes, "", "");
        for (doc, needle) in [
            (
                shape_rows(
                    r#"{"radius":0.0,"layers":[1],"component":"","isPour":true,
                        "rings":[],"extra":1}"#,
                ),
                "extra \"extra\"",
            ),
            (
                shape_rows(
                    r#"{"radius":1e999,"layers":[1],"component":"","isPour":false,"rings":[]}"#,
                ),
                "finite",
            ),
            (
                shape_rows(
                    r#"{"radius":0.0,"layers":[1,"2"],"component":"","isPour":false,"rings":[]}"#,
                ),
                "layers[1]",
            ),
            (
                shape_rows(
                    r#"{"radius":0.0,"layers":[1.5],"component":"","isPour":false,"rings":[]}"#,
                ),
                "integer layer id",
            ),
            (
                shape_rows(
                    r#"{"radius":0.0,"layers":[1],"component":5,"isPour":false,"rings":[]}"#,
                ),
                "component",
            ),
            (
                shape_rows(
                    r#"{"radius":0.0,"layers":[1],"component":"","isPour":"true","rings":[]}"#,
                ),
                "boolean",
            ),
            (
                shape_rows(
                    r#"{"radius":0.0,"layers":[1],"component":"","isPour":false,
                        "rings":[[[0.0]]]}"#,
                ),
                "two-element",
            ),
            (
                shape_rows(
                    r#"{"radius":0.0,"layers":[1],"component":"","isPour":false,
                        "rings":[[["0",0.0]]]}"#,
                ),
                "finite JSON number",
            ),
            (
                shape_rows(r#"{"radius":0.0}"#),
                "missing the required field \"layers\"",
            ),
        ] {
            let message = refusal(&doc);
            assert!(
                message.contains(needle),
                "{message} did not name {needle:?}"
            );
        }
        let parsed = |text: &str| -> Value { serde_json::from_str(text).unwrap() };
        assert!(
            refusal(&parsed(
                r#"{"schema":"boardwise.review-geometry/2","name":"n","shapes":[],
                "clearances":[],"connectivities":[]}"#
            ))
            .contains("unsupported review-geometry schema")
        );
        assert!(
            refusal(&parsed(
                r#"{"schema":"boardwise.review-geometry/1","name":"","shapes":[],
                "clearances":[],"connectivities":[]}"#
            ))
            .contains("non-empty name")
        );
        assert!(
            refusal(&parsed(
                r#"{"schema":"boardwise.review-geometry/1","name":"n","shapes":[],
                "clearances":[],"connectivities":[],"queries":[]}"#
            ))
            .contains("extra \"queries\"")
        );
        assert!(
            refusal(&parsed(
                r#"{"schema":"boardwise.review-geometry/1","name":"n","shapes":[]}"#
            ))
            .contains("clearances array")
        );
    }

    #[test]
    fn indices_are_checked_before_any_pair_is_measured() {
        let shapes = format!("{SQUARE_AT_ORIGIN},{SQUARE_FIVE_AWAY}");
        for (row, needle) in [
            (
                r#"{"queryId":"c0","a":[0],"b":[2],"sameLayerOnly":false,
                    "ignoreWithinComponent":false}"#,
                "shape index 2",
            ),
            (
                r#"{"queryId":"c0","a":[-1],"b":[0],"sameLayerOnly":false,
                    "ignoreWithinComponent":false}"#,
                "non-negative integer",
            ),
            (
                r#"{"queryId":"c0","a":[0.5],"b":[0],"sameLayerOnly":false,
                    "ignoreWithinComponent":false}"#,
                "non-negative integer",
            ),
            (
                r#"{"queryId":"c0","a":["0"],"b":[0],"sameLayerOnly":false,
                    "ignoreWithinComponent":false}"#,
                "shape index",
            ),
            (
                r#"{"queryId":"c0","a":[0],"b":[0],"sameLayerOnly":"yes",
                    "ignoreWithinComponent":false}"#,
                "boolean",
            ),
            (
                r#"{"queryId":"","a":[0],"b":[1],"sameLayerOnly":false,
                    "ignoreWithinComponent":false}"#,
                "non-empty string queryId",
            ),
            (
                r#"{"queryId":"c0","a":[0],"b":[1],"sameLayerOnly":false}"#,
                "missing the required field \"ignoreWithinComponent\"",
            ),
        ] {
            let message = refusal(&document(&shapes, row, ""));
            assert!(
                message.contains(needle),
                "{message} did not name {needle:?}"
            );
        }
        let message = refusal(&document(&shapes, "", r#"{"queryId":"u0","shapes":[0,7]}"#));
        assert!(message.contains("shape index 7"), "{message}");
    }

    #[test]
    fn a_repeated_query_id_is_refused_across_both_arrays() {
        let message = refusal(&document(
            &format!("{SQUARE_AT_ORIGIN},{SQUARE_FIVE_AWAY}"),
            r#"{"queryId":"q0","a":[0],"b":[1],"sameLayerOnly":false,
                "ignoreWithinComponent":false}"#,
            r#"{"queryId":"q0","shapes":[0,1]}"#,
        ));
        assert!(message.contains("repeats an earlier queryId"), "{message}");
    }

    #[test]
    fn project_json_answers_the_same_as_the_document_and_caps_the_body() {
        let text = format!(
            r#"{{"schema":"boardwise.review-geometry/1","name":"probe","shapes":[
                {SQUARE_AT_ORIGIN},{SQUARE_FIVE_AWAY}],"clearances":[
                {{"queryId":"c0","a":[0],"b":[1],"sameLayerOnly":true,
                  "ignoreWithinComponent":false}}],"connectivities":[]}}"#
        );
        let from_text = project_json(text.as_bytes()).expect("the body is answered");
        let from_value = project_document(&serde_json::from_str(&text).unwrap()).unwrap();
        assert_eq!(from_text, from_value);

        // One byte over the ceiling is refused by the cap, before the parse; a
        // body exactly at the ceiling is read (and then refused as bad JSON,
        // which is a different refusal).
        let over = vec![b' '; GEOMETRY_INPUT_LIMIT_BYTES + 1];
        let message = project_json(&over)
            .expect_err("the body is over the cap")
            .to_string();
        assert!(message.contains("byte limit"), "{message}");
        let at = vec![b' '; GEOMETRY_INPUT_LIMIT_BYTES];
        let message = project_json(&at)
            .expect_err("the body is not JSON")
            .to_string();
        assert!(!message.contains("byte limit"), "{message}");
        assert!(message.contains("JSON"), "{message}");
    }

    #[test]
    fn the_norm_is_cpythons_hypot_not_the_library_one() {
        // Three coordinates where CPython's `math.hypot` and `sqrt(x*x + y*y)`
        // disagree in the last bit; the expected values are read off `math.hypot`
        // itself (CPython 3.14). If this module ever went back to `f64::hypot` or
        // to a plain `sqrt`, the first three lines turn red.
        assert_eq!(
            python_hypot(90.64829097884925, 35.244146263474704),
            97.25873998375323
        );
        assert_eq!(
            python_hypot(29.487838738553023, 25.307402808679868),
            38.85868333322278
        );
        assert_eq!(
            python_hypot(46.23929196404248, 56.72666104358606),
            73.18460353441746
        );
        let plain_sqrt = (90.64829097884925_f64 * 90.64829097884925
            + 35.244146263474704 * 35.244146263474704)
            .sqrt();
        assert_ne!(
            python_hypot(90.64829097884925, 35.244146263474704),
            plain_sqrt
        );
        assert_eq!(python_hypot(3.0, 4.0), 5.0);
        assert_eq!(python_hypot(0.0, -0.0), 0.0);
        // The subnormal maximum takes CPython's `DBL_MIN` rescaling branch.
        assert_eq!(python_hypot(1e-320, 1e-320), 1.414e-320);
        assert_eq!(python_hypot(f64::INFINITY, 1.0), f64::INFINITY);
        assert!(python_hypot(f64::NAN, 1.0).is_nan());
    }

    #[test]
    fn the_document_walk_refuses_a_non_finite_number_no_field_reads() {
        // The shared walk is what stands between a future field and `inf`; the
        // refusal names the surface, which is why the two commands do not each
        // carry their own copy.
        let payload: Value = serde_json::from_str(r#"{"probe":1e999}"#).unwrap();
        let message = crate::review_math::require_finite_at(&payload, "$", "review-geometry")
            .expect_err("the number has no finite value")
            .to_string();
        assert!(message.contains("review-geometry"), "{message}");
        assert!(message.contains("non-finite"), "{message}");
        assert!(message.contains("$.probe"), "{message}");
    }
}
