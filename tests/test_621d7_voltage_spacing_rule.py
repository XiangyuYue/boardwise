"""621D7: ``pcb-voltage-spacing`` is one ``rule`` process, and Python only renders.

``require`` used to cost two batches (621C's required spacings and 621D1's four
clearance variants) and a Python judgement per pair. 621D7 asks **one**
``boardwise-cli rule`` for the whole rule: one row per net pair carrying the
verdict, the severity, the judged volts, the required mils and both readings. The
``off`` path is byte-for-byte the judgement it always was, and both paths meet in
one renderer, so this file pins the seam in seven groups:

1. **the process** — ``off`` starts nothing, ``require`` starts **one** process,
   ``argv[1]`` is ``rule``, and the document is the closed §3 root (four
   explicitly named clearance ids per pair, ``nets`` carrying the ground flag).
2. **the eleven shapes** 621C pinned still produce byte-identical ``asdict``
   rows in both modes, with the same severity sequence.
3. **the public fixture** — the ROBOT Finding+section digest is the frozen
   ``38256374…`` in both modes, one rule process, ``rules_errored == []``.
4. **the order** — UNKNOWN rows first by net name, then the pairs by sorted name,
   in both modes and in the document itself.
5. **the branches** — a pitch with no external pair (INFO), a same-footprint
   touching pair (WARN, not a pitch), a same-nominal pair nothing can measure
   (dropped) and a >1000 V swing bound (band unknown).
6. **the refusals** — a missing binary, a bad schema/name, a bad row field, a
   wrong row count, a repeated id, a mixed null, a non-finite distance, an
   unknown verdict, an over-limit batch, an empty batch and a broken backend;
   every one of them is named, and none of them is answered in Python.
7. **the sentinels** — a stub that judges 311/311 at 0 V, one that drops the
   ignore variant and one that reverses the rows must all be caught.

**The process is a stub, not the binary.** ``require`` is driven against a stub
``_run_process`` that answers the document with Python's own arithmetic —
``geometry``'s ``_best_pair`` over the rebuilt shape records and the band table —
so this file pins the *seam* (what Python asks, what it accepts, how it renders)
and not the Rust kernel, which has its own tests. The one delegation: the parse
channels D2–D6 own are driven ``off`` inside the ROBOT run
(:func:`parse_in_python`), because the subject here is the rule channel.
"""

from __future__ import annotations

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import subprocess

import pytest

from boardwise import cli
from boardwise.core import measuremath
from boardwise.core import reviewmath as core_reviewmath
from boardwise.core import rulejson
from boardwise.core.designintent import DesignIntent, IntentRail
from boardwise.core.geometry import PadGeometry, Point
from boardwise.core.measure import _Shape, _best_pair
from boardwise.engines.pcbreview import run_pcb_review
from boardwise.rules import reviewmath
from boardwise.rules.pcb import ipc
from boardwise.rules.pcb.base import PcbReviewContext
from boardwise.rules.pcb.ipc import VoltageSpacing, declared_voltages
from tools.differential_compare import canonical_bytes

#: 126c's synthetic vocabulary is reused rather than a second fixture language;
#: 621C's eleven shapes are the parity corpus, unmoved.
from test_126c_pcb_ipc_rules import _board, _contract, _ctx, _pad, _track
from test_621c_voltage_spacing_rust import _cases, _rails

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/ProPrj_ROBOT ctrl FOC_2026-09-16.epro2"
INTENT_PATH = ROOT / "blocklib/intents/robot-ctrl-foc.intent.json"

#: The ROBOT fixture's Finding+section+voltages+conflicts, re-pinned after the
#: architecture established VCC and 653 retired the false circle-outline note.
#: Off and require produce the same document, not two backend-specific answers.
ROBOT_SHA256 = "55ef17c4519c1a761f24d63f5d06d2debb86b105b9d1989d641b61cbf4d2a71c"

#: The oracle's own copy of the band table, taken before any test can patch the
#: rule's call site (``test_require_does_not_recompute_the_band`` patches it).
_ORACLE_TABLE = ipc.required_spacing_mil

#: One pair, one row: the four variants every pair's document names explicitly.
VARIANT_FIELDS = ("sameLayer", "sameLayerIgnore", "planView", "planViewIgnore")


# ---------------------------------------------------------------------------
# the process seam: a stub that answers the document the way the kernel does
# ---------------------------------------------------------------------------


def _completed(stdout: bytes = b"", stderr: bytes = b"", returncode: int = 0):
    return subprocess.CompletedProcess([], returncode, stdout, stderr)


def _rebuild(document: list[dict]) -> list:
    """The document's shape records as ``_Shape`` objects, index-labelled."""
    shapes = []
    for index, record in enumerate(document):
        rings = [
            [Point(float(x), float(y)) for x, y in ring] for ring in record["rings"]
        ]
        shapes.append(
            _Shape(
                list(rings[0]) if rings else [],
                float(record["radius"]),
                {int(layer) for layer in record["layers"]},
                f"shape-{index}",
                kind="pour" if record["isPour"] else "element",
                component=str(record["component"]),
                is_pour=bool(record["isPour"]),
                rings=rings if len(rings) > 1 else None,
            )
        )
    return shapes


def _no_reading() -> dict:
    return {"a": None, "b": None, "distance": None}


def _measure(shapes: list, query: dict) -> dict:
    """One clearance question, answered by the geometry kernel's own function."""
    found = _best_pair(
        [shapes[index] for index in query["a"]],
        [shapes[index] for index in query["b"]],
        same_layer_only=query["sameLayerOnly"],
        ignore_within_component=query["ignoreWithinComponent"],
    )
    if found is None:
        return _no_reading()
    distance, shape_a, shape_b = found
    order = {id(shape): number for number, shape in enumerate(shapes)}
    return {
        "a": order[id(shape_a)],
        "b": order[id(shape_b)],
        "distance": float(distance),
    }


def _shares(shapes: list, reading: dict) -> bool:
    if reading["distance"] is None:
        return False
    return bool(shapes[reading["a"]].layers & shapes[reading["b"]].layers)


def _overlapping(shapes: list, reading: dict) -> bool:
    return _shares(shapes, reading) and reading["distance"] == 0.0


def _within_one_footprint(shapes: list, reading: dict) -> bool:
    if reading["distance"] is None:
        return False
    component = shapes[reading["a"]].component
    return bool(component) and component == shapes[reading["b"]].component


def _answer(
    request: dict,
    *,
    swing=None,
    ignore_variant: bool = True,
    reverse: bool = False,
) -> dict:
    """The rule document answered the way ``boardwise-cli rule`` must answer it.

    ``best_pair`` and the band table are Python's — the stub stands in for the
    Rust kernel, so it answers with the arithmetic that kernel is required to
    reproduce. ``swing``/``ignore_variant``/``reverse`` are the mutation hooks
    :func:`test_the_sentinels_break_the_parity` fires.
    """
    shapes = _rebuild(request["shapes"])
    clearances = {
        row["queryId"]: _measure(shapes, row) for row in request["clearances"]
    }
    volts = {net["net"]: float(net["volts"]) for net in request["nets"]}
    grounds = {net["net"] for net in request["nets"] if net["isGround"]}
    rows = [
        _pair_answer(
            shapes,
            pair,
            clearances,
            volts,
            grounds,
            swing=swing,
            ignore_variant=ignore_variant,
        )
        for pair in request["pairs"]
    ]
    if reverse:
        rows.reverse()
    return {
        "schema": rulejson.RULE_SCHEMA,
        "name": rulejson.VOLTAGE_SPACING_NAME,
        "pairs": rows,
    }


def _pick(shapes: list, clearances: dict, same_id: str, plan_id: str) -> dict:
    """§2.1's selection: same-layer first, then a projection that shares a layer."""
    reading = clearances[same_id]
    if reading["distance"] is None:
        projected = clearances[plan_id]
        if projected["distance"] is not None and _shares(shapes, projected):
            return projected
    return reading


def _pair_answer(
    shapes, pair, clearances, volts, grounds, *, swing, ignore_variant
) -> dict:
    """§2's judgement order, in the shape §3's row states."""
    first, second = pair["netA"], pair["netB"]
    volts_a, volts_b = volts[first], volts[second]
    differential = abs(volts_a - volts_b)
    same_nominal = differential <= 1e-9
    measured = _pick(shapes, clearances, pair["sameLayer"], pair["planView"])
    row = {
        "queryId": pair["queryId"],
        "verdict": None,
        "severity": None,
        "sameNominal": same_nominal,
        "judgedVolts": None,
        "requiredMil": None,
        "measured": measured,
        "pitch": False,
        "external": _no_reading(),
    }
    if first in grounds and second in grounds:
        row["verdict"] = "exempt_one_node"
        return row
    if (
        same_nominal
        and measured["distance"] is not None
        and _overlapping(shapes, measured)
        and measured["distance"] <= 0.0
    ):
        row["verdict"] = "exempt_one_node"
        return row
    if measured["distance"] is None:
        row["verdict"] = "unmeasurable"
        row["measured"] = _no_reading()
        return row
    judged = max(abs(volts_a), abs(volts_b)) if same_nominal else differential
    if swing is not None:
        judged = swing(judged, volts_a, volts_b, same_nominal)
    row["judgedVolts"] = float(judged)
    needed = _ORACLE_TABLE(judged)
    if needed is None:
        row["verdict"] = "band_unknown"
        row["severity"] = "INFO"
        return row
    row["requiredMil"] = float(needed)
    if measured["distance"] + 1e-9 >= needed:
        row["verdict"] = "pass"
        return row
    row["verdict"] = "shortfall"
    touching = _overlapping(shapes, measured) and measured["distance"] <= 0.0
    pitch = _within_one_footprint(shapes, measured) and not touching
    if pitch:
        if ignore_variant:
            external = _pick(
                shapes, clearances, pair["sameLayerIgnore"], pair["planViewIgnore"]
            )
        else:
            external = measured
        row["pitch"] = True
        row["external"] = external
        passes = external["distance"] is not None and external["distance"] + 1e-9 >= needed
        row["severity"] = "INFO" if (passes or external["distance"] is None) else "WARN"
    else:
        row["severity"] = "WARN"
    return row


class RuleStub:
    """A ``_run_process`` that records the call and answers the rule document."""

    def __init__(self, respond=None):
        self.calls: list[dict] = []
        self._respond = respond or (
            lambda request: json.dumps(_answer(request)).encode("utf-8")
        )

    def __call__(self, argv, payload, timeout):
        request = json.loads(payload)
        self.calls.append({"argv": list(argv), "request": request})
        return _completed(self._respond(request))

    @property
    def only(self) -> dict:
        assert len(self.calls) == 1, self.calls
        return self.calls[0]

    @property
    def rules(self) -> list[dict]:
        return [call for call in self.calls if call["argv"][1] == rulejson.RULE_COMMAND]


@pytest.fixture
def stub(monkeypatch):
    """The rule channel's process, with a binary path that need not exist."""
    installed = RuleStub()
    monkeypatch.setattr(core_reviewmath, "_run_process", installed)
    monkeypatch.setattr(
        core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )
    return installed


@pytest.fixture
def parse_in_python(monkeypatch):
    """The parse channels D2–D6 own run ``off`` while the rule channel is ``require``.

    ``run_pcb_review`` re-reads the board and its netlist view, and under
    ``require`` those parses would open ``model`` batches of their own — not this
    batch's subject, and not something a stub can answer. The two entry points
    (``extract_board``, ``build_design_model``) are wrapped so the mode is ``off``
    for the duration of one call and put back afterwards, which leaves the *rule*
    call as the only ``require`` one.
    """
    from boardwise.parsers import epro2_model, epru

    def forced_off(real):
        def off(*args, **kwargs):
            previous = os.environ.get(reviewmath.MODE_ENV)
            os.environ[reviewmath.MODE_ENV] = "off"
            try:
                return real(*args, **kwargs)
            finally:
                if previous is None:
                    os.environ.pop(reviewmath.MODE_ENV, None)
                else:
                    os.environ[reviewmath.MODE_ENV] = previous

        return off

    for module, name in (
        (epru, "extract_board"),
        (epro2_model, "build_design_model"),
    ):
        monkeypatch.setattr(module, name, forced_off(getattr(module, name)))


def _modes(monkeypatch, mode: str) -> None:
    monkeypatch.setenv(reviewmath.MODE_ENV, mode)


def _rows(ctx) -> list[dict]:
    return [asdict(finding) for finding in VoltageSpacing().check(ctx)]


# ---------------------------------------------------------------------------
# §5.1 the process: off starts nothing, require starts one `rule`
# ---------------------------------------------------------------------------


def test_off_starts_no_process_and_require_is_one_rule_process(monkeypatch, stub):
    ctx, _ = _cases()["warn-24v-gnd"]
    _modes(monkeypatch, "off")
    assert _rows(ctx) != []
    assert stub.calls == [], "off starts no process at all"

    _modes(monkeypatch, "require")
    VoltageSpacing().check(ctx)
    call = stub.only
    assert call["argv"][1] == rulejson.RULE_COMMAND == "rule"
    request = call["request"]
    assert request["schema"] == rulejson.RULE_SCHEMA == "boardwise.review-rule/1"
    assert request["name"] == rulejson.VOLTAGE_SPACING_NAME == "pcb-voltage-spacing"
    assert sorted(request) == ["clearances", "name", "nets", "pairs", "schema", "shapes"]
    assert len(request["pairs"]) == 1
    pair = request["pairs"][0]
    assert sorted(pair) == ["netA", "netB", "planView", "planViewIgnore", "queryId",
                            "sameLayer", "sameLayerIgnore"]
    assert (pair["netA"], pair["netB"]) == ("+24V", "GND")
    assert [pair[field] for field in VARIANT_FIELDS] == [
        row["queryId"] for row in request["clearances"]
    ], "four ids, named by the pair rather than by position"
    assert [row["sameLayerOnly"] for row in request["clearances"]] == [
        True,
        True,
        False,
        False,
    ]
    assert [row["ignoreWithinComponent"] for row in request["clearances"]] == [
        False,
        True,
        False,
        True,
    ]
    assert request["nets"] == [
        {"net": "+24V", "volts": 24.0, "isGround": False},
        {"net": "GND", "volts": 0.0, "isGround": True},
    ]
    assert "where" not in json.dumps(request), "the provenance text stays in Python"


def test_off_keeps_the_python_call_per_pair(monkeypatch):
    """The three module-level names the off path has always used, in that order."""
    ctx, _ = _cases()["swing-bound-311v"]
    _modes(monkeypatch, "off")
    gaps: list[dict] = []
    bands: list[float] = []
    real_gap = ipc._gap
    real_table = ipc.required_spacing_mil

    def counting_gap(board, first, second, **kwargs):
        gaps.append(kwargs)
        return real_gap(board, first, second, **kwargs)

    def counting_table(judged):
        bands.append(judged)
        return real_table(judged)

    monkeypatch.setattr(ipc, "_gap", counting_gap)
    monkeypatch.setattr(ipc, "required_spacing_mil", counting_table)
    findings = VoltageSpacing().check(ctx)
    assert [finding.severity for finding in findings] == ["WARN"]
    assert len(gaps) == 1 and gaps[0] == {}, "one reading, no batch handed in"
    assert bands == [311.0], "one band lookup, with the swing bound"


def test_require_does_not_recompute_the_band(monkeypatch, stub):
    ctx, _ = _cases()["swing-bound-311v"]

    def boom(judged):
        raise AssertionError("require renders the row, it does not judge again")

    _modes(monkeypatch, "require")
    monkeypatch.setattr(ipc, "required_spacing_mil", boom)
    monkeypatch.setattr(ipc, "_gap", boom)
    monkeypatch.setattr(ipc, "_same_potential", boom)
    findings = VoltageSpacing().check(ctx)
    assert [finding.severity for finding in findings] == ["WARN"]
    assert len(stub.rules) == 1


# ---------------------------------------------------------------------------
# §5.2 the eleven shapes 621C pinned, both modes, field by field
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("case", sorted(_cases()))
def test_off_and_require_reach_the_same_rows(monkeypatch, stub, case):
    ctx, expected = _cases()[case]
    _modes(monkeypatch, "off")
    off = _rows(ctx)
    assert stub.calls == [], "off starts no process"
    _modes(monkeypatch, "require")
    require = _rows(ctx)
    assert off == require, case
    assert [row["severity"] for row in require] == expected, case
    assert len(stub.rules) <= 1, case


# ---------------------------------------------------------------------------
# §5.3 the public fixture: the frozen digest, both modes, one rule process
# ---------------------------------------------------------------------------


def _robot_payload(findings, section, model, intent) -> dict:
    ctx = PcbReviewContext(board=None, model=model, intent=intent, module_of={})
    voltages, conflicts = declared_voltages(ctx, model)
    return {
        "findings": [asdict(finding) for finding in findings],
        "section": section,
        "voltages": {
            net: [value, where] for net, (value, where) in sorted(voltages.items())
        },
        "conflicts": conflicts,
    }


def test_the_robot_fixture_is_byte_identical_in_both_modes(
    monkeypatch, stub, parse_in_python
):
    intent = DesignIntent.load(INTENT_PATH)
    _modes(monkeypatch, "off")
    model, _ = cli._load_model(FIXTURE, view="schematic")
    digests = {}
    for mode in ("off", "require"):
        _modes(monkeypatch, mode)
        findings, section = run_pcb_review(
            FIXTURE, model=model, intent=intent, rules=[VoltageSpacing()]
        )
        digests[mode] = hashlib.sha256(
            canonical_bytes(_robot_payload(findings, section, model, intent))
        ).hexdigest()
        assert digests[mode] == ROBOT_SHA256, (mode, digests[mode])
        assert section["rules_errored"] == [], mode
        assert section["boards"][0]["checksRun"] == ["pcb-voltage-spacing"], mode
    assert len(stub.rules) == 1, stub.calls
    request = stub.rules[0]["request"]
    assert [pair["queryId"] for pair in request["pairs"]] == ["p0", "p1", "p2"]
    assert [(pair["netA"], pair["netB"]) for pair in request["pairs"]] == [
        ("+12V", "GND"),
        ("+12V", "VCC"),
        ("GND", "VCC"),
    ]
    assert len(request["clearances"]) == 12, "3 net pairs × 4 variants, one document"
    assert len(request["shapes"]) == 295 + 97 + 37, "the three nets' own records"
    assert {net["net"]: (net["volts"], net["isGround"]) for net in request["nets"]} == {
        "+12V": (12.0, False),
        "GND": (0.0, True),
        "VCC": (3.3, False),
    }
    assert digests["off"] == digests["require"] == ROBOT_SHA256


# ---------------------------------------------------------------------------
# §5.4 the order: UNKNOWN first by name, then the pairs by sorted name
# ---------------------------------------------------------------------------


def _ordered_ctx() -> PcbReviewContext:
    """Two unpriced rails, three priced nets 2 mil apart — five rows, in order."""
    return _ctx(
        _board(
            [
                _pad("J1", "1", x=0.0, y=0.0, net="+24V"),
                _pad("J2", "1", x=42.0, y=0.0, net="+5V"),
                _pad("J3", "1", x=0.0, y=42.0, net="GND"),
                _pad("J4", "1", x=600.0, y=0.0, net="VCC"),
                _pad("J5", "1", x=700.0, y=0.0, net="VREF"),
            ],
            [],
        ),
        None,
        _contract(
            rails=[
                IntentRail(net="+24V", slots={"voltage": "24V"}),
                IntentRail(net="+5V", slots={"voltage": "5V"}),
                IntentRail(net="VCC", slots={}),
                IntentRail(net="VREF", slots={}),
            ]
        ),
    )


def test_the_rows_arrive_in_the_rules_own_order(monkeypatch, stub):
    ctx = _ordered_ctx()
    _modes(monkeypatch, "off")
    off = [(row["severity"], row["target"]["net_refs"]) for row in _rows(ctx)]
    assert off == [
        ("INFO", ["VCC"]),
        ("INFO", ["VREF"]),
        ("WARN", ["+24V", "+5V"]),
        ("WARN", ["+24V", "GND"]),
        ("WARN", ["+5V", "GND"]),
    ]
    _modes(monkeypatch, "require")
    require = [(row["severity"], row["target"]["net_refs"]) for row in _rows(ctx)]
    assert require == off
    request = stub.only["request"]
    assert [pair["queryId"] for pair in request["pairs"]] == ["p0", "p1", "p2"]
    assert [(pair["netA"], pair["netB"]) for pair in request["pairs"]] == [
        ("+24V", "+5V"),
        ("+24V", "GND"),
        ("+5V", "GND"),
    ]
    assert [net["net"] for net in request["nets"]] == ["+24V", "+5V", "GND"]


# ---------------------------------------------------------------------------
# §5.5 the branches: pitch-without-external, same-footprint touch, drop, band
# ---------------------------------------------------------------------------


def _pitch_without_external() -> PcbReviewContext:
    """``U1``'s own two pads 2 mil apart, and no other copper of either net on 1."""
    return _ctx(
        _board(
            [
                _pad("U1", "1", x=0.0, y=0.0, net="HV"),
                _pad("U1", "2", x=42.0, y=0.0, net="GND"),
            ],
            [],
        ),
        None,
        _rails(("HV", "311V")),
    )


def _same_footprint_touch() -> PcbReviewContext:
    return _ctx(
        _board(
            [
                _pad("U1", "1", x=0.0, y=0.0, net="RAIL_A"),
                _pad("U1", "2", x=0.0, y=0.0, net="RAIL_B"),
            ],
            [],
        ),
        None,
        _rails(("RAIL_A", "5V"), ("RAIL_B", "12V")),
    )


def _same_nominal_cross_layer() -> PcbReviewContext:
    def pad(component: str, pin: str, x: float, net: str, layer_id: int) -> PadGeometry:
        return PadGeometry(
            id=f"{component}.{pin}",
            component=component,
            pin_number=pin,
            net=net,
            footprint_layer_id=layer_id,
            x=x,
            y=0.0,
            width=40.0,
            height=40.0,
            shape="RECT",
            angle=0.0,
        )

    return _ctx(
        _board(
            [
                pad("J1", "1", 0.0, "RAIL_A", 1),
                pad("J2", "1", 0.0, "RAIL_B", 2),
            ],
            [],
        ),
        None,
        _rails(("RAIL_A", "5V"), ("RAIL_B", "5V")),
    )


def _over_the_band() -> PcbReviewContext:
    return _ctx(
        _board(
            [
                _pad("J1", "1", x=0.0, y=0.0, net="HV2"),
                _pad("J2", "1", x=200.0, y=0.0, net="HV3"),
            ],
            [],
        ),
        None,
        _rails(("HV2", "1200V"), ("HV3", "1200V")),
    )


@pytest.mark.parametrize(
    "builder, severity, fragment, verdict",
    [
        (
            _pitch_without_external,
            "INFO",
            "no pair of these two nets outside that footprint is measurable",
            "shortfall",
        ),
        (
            _same_footprint_touch,
            "WARN",
            "is a short, not merely a tight gap",
            "shortfall",
        ),
        (
            _over_the_band,
            "INFO",
            "above the 1000 V the simplified IPC-2221",
            "band_unknown",
        ),
    ],
)
def test_the_branches_pin_their_own_row(
    monkeypatch, stub, builder, severity, fragment, verdict
):
    ctx = builder()
    _modes(monkeypatch, "off")
    off = _rows(ctx)
    assert [row["severity"] for row in off] == [severity]
    assert fragment in off[0]["message"], off[0]["message"]
    _modes(monkeypatch, "require")
    require = _rows(ctx)
    assert require == off
    row = _answer(stub.only["request"])["pairs"][0]
    assert row["verdict"] == verdict, row
    if verdict == "shortfall" and severity == "INFO":
        assert row["pitch"] is True
    if verdict == "shortfall" and severity == "WARN":
        assert row["pitch"] is False, "a short is never a pitch"


def test_a_same_nominal_pair_nothing_can_measure_is_dropped(monkeypatch, stub):
    ctx = _same_nominal_cross_layer()
    _modes(monkeypatch, "off")
    assert _rows(ctx) == []
    _modes(monkeypatch, "require")
    assert _rows(ctx) == []
    row = _answer(stub.only["request"])["pairs"][0]
    assert row["verdict"] == "unmeasurable"
    assert row["measured"] == {"a": None, "b": None, "distance": None}
    assert row["severity"] is None


# ---------------------------------------------------------------------------
# §5.6 the refusals: named, one per way the answer can be wrong
# ---------------------------------------------------------------------------


SYNTHETIC_BOARD = _board(
    [
        _pad("J1", "1", x=0.0, y=0.0, net="+24V"),
        _pad("J2", "1", x=42.0, y=0.0, net="GND"),
    ],
    [],
)
SYNTHETIC_PRICED = {
    "+24V": (24.0, "contract requirements.rails[net=+24V].voltage = '24V'"),
    "GND": (0.0, "ground net — the board's 0 V reference"),
}


def _ask(stub):
    return rulejson.voltage_spacing(SYNTHETIC_BOARD, SYNTHETIC_PRICED, ["+24V", "GND"])


def _mutator(**kwargs):
    def respond(request):
        answer = _answer(request)
        answer.update(kwargs.pop("root", {}))
        if kwargs:
            target, change = next(iter(kwargs.items()))
            change(answer["pairs"][0])
        return json.dumps(answer).encode("utf-8")

    return respond


def test_the_row_as_answered_is_rebuilt_into_the_python_readings(monkeypatch, stub):
    """The happy path first, so the refusals below are about one thing each."""
    rows = _ask(stub)
    row = rows[("+24V", "GND")]
    assert row.verdict == "shortfall" and row.severity == "WARN"
    assert row.judged_volts == 24.0 and row.required_mil == 4.0
    assert row.same_nominal is False and row.pitch is False
    assert row.measured.distance == 2.0
    assert (row.measured.net_a, row.measured.net_b) == ("+24V", "GND")
    assert row.measured.overlapping is False
    assert row.measured.shared_layer_ids == [1]
    assert row.measured.within_one_footprint is False
    assert row.external is None


@pytest.mark.parametrize(
    "respond, fragment",
    [
        (
            lambda request: json.dumps(
                {**_answer(request), "schema": "boardwise.review-geometry/1"}
            ).encode(),
            "not the 'boardwise.review-rule/1' it was asked for",
        ),
        (
            lambda request: json.dumps(
                {**_answer(request), "name": "pcb-track-ampacity"}
            ).encode(),
            "not the 'pcb-voltage-spacing' the batch asked about",
        ),
        (
            lambda request: json.dumps(
                {**_answer(request), "extra": []}
            ).encode(),
            "which the schema does not carry",
        ),
        (
            lambda request: json.dumps(
                {
                    **_answer(request),
                    "pairs": [],
                }
            ).encode(),
            "for the 1 queried",
        ),
    ],
)
def test_a_malformed_answer_is_refused(monkeypatch, stub, respond, fragment):
    monkeypatch.setattr(stub, "_respond", respond)
    with pytest.raises(rulejson.ReviewMathBackendError) as caught:
        _ask(stub)
    assert fragment in str(caught.value), str(caught.value)


def _row_change(**changes):
    def change(row):
        row.update(changes)

    return {"row": change}


def _row_drop(field: str):
    def change(row):
        row.pop(field)

    return {"row": change}


@pytest.mark.parametrize(
    "mutate, fragment",
    [
        (_row_drop("verdict"), "without field(s) ['verdict']"),
        (_row_change(verdict="warn"), "which is not one of the five exits"),
        (
            _row_change(verdict="pass", severity=None, measured=_no_reading()),
            "with no reading at all",
        ),
        (_row_change(severity="ERROR"), "not one of (WARN, INFO)"),
        (_row_change(verdict="band_unknown", severity="WARN", requiredMil=None),
         "a band the table cannot price is reported as INFO"),
        (_row_change(requiredMil=None),
         "states pairs[0].requiredMil as None (NoneType), not a JSON float"),
        (_row_change(judgedVolts=24), "not a JSON float"),
        (_row_change(judgedVolts=float("inf")), "which is not finite"),
        (
            {"row": lambda row: row["measured"].update(distance=None)},
            "with a null distance but a shape index",
        ),
        (
            {"row": lambda row: row["measured"].update(a=99)},
            "which is not one of the shape indices its query named",
        ),
        (
            {"row": lambda row: row["measured"].update(distance=2)},
            "not a JSON float",
        ),
        (
            {"row": lambda row: row["measured"].update(extra=1)},
            "which the schema does not carry",
        ),
        (_row_change(sameNominal=True), "which are two different nominal potentials"),
        (_row_change(pitch=True), "the pitch reading is the closest pair's own identity"),
        (
            {"row": lambda row: row.update(pitch=True, external={"a": 0, "b": 1,
                                                                "distance": 2.0})},
            "the pitch reading is the closest pair's own identity",
        ),
        (
            {
                "row": lambda row: row.update(
                    verdict="pass", severity=None, pitch=False,
                    external={"a": None, "b": None, "distance": None},
                )
            },
            "as a pass, but its own numbers are",
        ),
    ],
)
def test_a_bad_row_field_is_refused(monkeypatch, stub, mutate, fragment):
    monkeypatch.setattr(stub, "_respond", _mutator(**mutate))
    with pytest.raises(rulejson.ReviewMathBackendError) as caught:
        _ask(stub)
    assert fragment in str(caught.value), str(caught.value)


SYNTHETIC_THREE = _board(
    [
        _pad("J1", "1", x=0.0, y=0.0, net="+24V"),
        _pad("J2", "1", x=42.0, y=0.0, net="+5V"),
        _pad("J3", "1", x=0.0, y=42.0, net="GND"),
    ],
    [],
)
SYNTHETIC_THREE_PRICED = {
    "+24V": (24.0, "contract"),
    "+5V": (5.0, "contract"),
    "GND": (0.0, "ground net — the board's 0 V reference"),
}


def _ask_three(stub):
    return rulejson.voltage_spacing(
        SYNTHETIC_THREE, SYNTHETIC_THREE_PRICED, ["+24V", "+5V", "GND"]
    )


def test_a_repeated_row_id_is_refused(monkeypatch, stub):
    """Two rows under one ``queryId`` is one pair answering for another."""

    def respond(request):
        answer = _answer(request)
        answer["pairs"][1]["queryId"] = answer["pairs"][0]["queryId"]
        return json.dumps(answer).encode("utf-8")

    monkeypatch.setattr(stub, "_respond", respond)
    with pytest.raises(rulejson.ReviewMathBackendError) as caught:
        _ask_three(stub)
    assert "not the 'p1' it was asked for" in str(caught.value), str(caught.value)


def test_the_row_order_sentinel_is_refused_here_too(monkeypatch, stub):
    monkeypatch.setattr(
        stub,
        "_respond",
        lambda request: json.dumps(_answer(request, reverse=True)).encode(),
    )
    with pytest.raises(rulejson.ReviewMathBackendError) as caught:
        _ask_three(stub)
    assert "not the 'p0' it was asked for" in str(caught.value), str(caught.value)


def test_an_over_limit_batch_is_refused_whole_and_never_split(monkeypatch, stub):
    """1024 pairs is the last one that fits 4096 clearance queries; 1025 is not."""
    names = [f"N{index:03d}" for index in range(46)]  # 46·45/2 = 1035 pairs
    priced = {name: (float(index), "synthetic") for index, name in enumerate(names)}
    with pytest.raises(rulejson.ReviewMathBackendError) as caught:
        rulejson.voltage_spacing(SYNTHETIC_BOARD, priced, names)
    message = str(caught.value)
    assert "1035 net pairs" in message and "4140 clearance queries" in message
    assert "refused whole" in message
    assert stub.calls == [], "refused before the process starts, never split"


def test_a_missing_binary_is_a_named_refusal_not_a_python_answer(monkeypatch):
    ctx, _ = _cases()["warn-24v-gnd"]
    _modes(monkeypatch, "require")
    monkeypatch.setenv(core_reviewmath.BINARY_ENV, "/nonexistent/boardwise-cli")
    with pytest.raises(core_reviewmath.ReviewMathBackendError) as caught:
        VoltageSpacing().check(ctx)
    message = str(caught.value)
    assert "no binary is there" in message, message
    assert "nonexistent" in message and "boardwise-cli" in message, message


def test_a_backend_failure_is_one_named_broken_rule(monkeypatch):
    from boardwise.engines.review import _run_rules

    _modes(monkeypatch, "require")
    monkeypatch.setattr(
        core_reviewmath, "resolve_binary", lambda environ=None: Path("boardwise-cli")
    )

    def refuse(argv, payload, timeout):
        raise OSError("no such binary")

    monkeypatch.setattr(core_reviewmath, "_run_process", refuse)
    ctx, _ = _cases()["swing-bound-311v"]
    collector: list[str] = []
    findings = _run_rules(ctx, [VoltageSpacing()], rules_errored=collector)
    assert findings == [], "nothing is answered in Python when the backend fails"
    assert collector == ["pcb-voltage-spacing"]
    # The exit code is a function of the findings (4212/0412's own summary), and
    # `rules_errored` is a report note: an empty finding list is the same code.
    assert findings == []


def test_one_priced_net_starts_no_process(monkeypatch, stub):
    ctx = _ctx(
        _board([_pad("G1", "1", x=0.0, y=0.0, net="GND")], []),
        None,
        _contract(rails=[IntentRail(net="VCC", slots={})]),
    )
    _modes(monkeypatch, "require")
    VoltageSpacing().check(ctx)
    assert stub.calls == [], "one priced net is no pair, so no document"


# ---------------------------------------------------------------------------
# §5.7 the sentinels: each mutation must break the parity this file pins
# ---------------------------------------------------------------------------


def _parity_of(monkeypatch, ctx, responder) -> tuple[list[dict], list[dict]]:
    _modes(monkeypatch, "off")
    off = _rows(ctx)
    _modes(monkeypatch, "require")
    monkeypatch.setattr(core_reviewmath, "_run_process", RuleStub(responder))
    return off, _rows(ctx)


def test_the_swing_bound_sentinel_breaks_the_parity(monkeypatch):
    """A kernel that judged 311/311 at 0 V would render a different row."""
    ctx, _ = _cases()["swing-bound-311v"]
    off, require = _parity_of(
        monkeypatch,
        ctx,
        lambda request: json.dumps(
            _answer(request, swing=lambda judged, a, b, same: 0.0 if same else judged)
        ).encode(),
    )
    assert [row["severity"] for row in off] == ["WARN"]
    assert "max(|311|,|311|) = 311 V is judged" in off[0]["message"]
    assert require == [], "judged at 0 V the pair sits inside the 4 mil band"
    assert off != require, "the parity assertion must catch this"


def test_the_ignore_variant_sentinel_breaks_the_parity(monkeypatch):
    """A kernel that forgot ``ignoreWithinComponent`` would report the pitch twice."""
    ctx, _ = _cases()["pitch-info"]
    off, require = _parity_of(
        monkeypatch,
        ctx,
        lambda request: json.dumps(_answer(request, ignore_variant=False)).encode(),
    )
    assert [row["severity"] for row in off] == ["INFO"]
    assert [row["severity"] for row in require] == ["WARN"], "the parity must catch it"
    assert require != off

