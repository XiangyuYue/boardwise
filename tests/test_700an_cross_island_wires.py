"""700AN: a page joins two islands by label or flag, never by a conductor.

The defect this pins: a low-pass + divider page declared the two sub-circuits as
two page-level modules with ``flow[].mainPath``, and the page compiler drew one
long wire between the two module ports. Compile, findings and lint were all green
and the drawing was still rejected by eye, because "跨岛 0 导线，只凭标签/旗标，没有
例外" (`docs/schematic-style-spec.md` S-15, `docs/multi-island-design.md` sec.7)
is a rule of the drawing, not a preference of the checker.

Two contracts replace the old whole-wire exception, and each is pinned by a
mutation that has to turn the test red:

* :func:`boardwise.engines.pagecompiler.compile_page` refuses a page-level
  ``flow[].mainPath`` **before any geometry** — zero candidates, one
  ``presentation-poor`` failure per marked edge, naming
  ``presentationSpec.flow[from->to]`` and the two ways out (merge the modules, or
  drop the mark). Ordinary flow edges and ``mainPaths[]`` (the intra-island chain,
  a different field) are untouched.
* :func:`boardwise.engines.readability.check_page` refuses the *declaration*
  (``cross-island-main-path``) and, independently, any conductor whose outer ends
  land in two module frames (``cross-module-wire``) — the second fires with no
  mark at all, so a hand-built `LayoutPlan` cannot bypass the compiler.

A legal boundary (a label at each end on the same net) and a page with no
crossing conductor must still pass: that is the negative control, and a rule
that also rejected those would be a different rule.
"""

from __future__ import annotations

import test_053b_drawcompiler as b053

from boardwise.core.circuitspec import CircuitSpec
from boardwise.core.layoutplan import (
    LayoutLabel,
    LayoutPart,
    LayoutPlan,
    LayoutSegment,
    LayoutSource,
)
from boardwise.core.pagelayoutplan import PageLayoutPlan, PageModule
from boardwise.core.presentationspec import PresentationSpec
from boardwise.core.symbolprofile import SymbolPin, SymbolProfile
from boardwise.engines import pagecompiler as pc
from boardwise.engines import readability
from boardwise.engines.readability import (
    KIND_CROSS_ISLAND_MAIN_PATH,
    KIND_CROSS_MODULE_WIRE,
    check_page,
)

PROV = "verified_recipe"
HASH = "a" * 64
PAGE = pc.PageCompileBudget(page_box=(0.0, 0.0, 1169.0, 826.0))
RES = "RES-2P"


# --------------------------------------------------------------- fixtures


def library() -> dict[str, SymbolProfile]:
    """053B's symbol book plus the filtered-rail flag (one 0402 definition)."""
    book = b053.library()
    book["PWR-3V3F"] = b053.flag("PWR-3V3F")
    return book


def part(part_id: str, symbol: str, value: str = "") -> dict:
    return {"id": part_id, "symbolRef": symbol, "value": value, "provenance": PROV}


def net(net_id: str, cls: str, members: list[str]) -> dict:
    return {"id": net_id, "class": cls, "members": list(members),
            "provenance": PROV}


def rc_circuit() -> CircuitSpec:
    """The RC shape: a regulator with its capacitors, then R1/C3 as a low-pass.

    ``3V3`` is the rail both modules hang on (a bus, so it is a flag at each end);
    ``3V3F`` is the filter node and lives inside the low-pass module only.
    """
    return CircuitSpec.from_dict({
        "parts": [
            part("U1", "AMS1117-3.3", "AMS1117-3.3"),
            part("C1", "C0805", "10u"),
            part("C2", "C0402", "22µF"),
            part("R1", "R-AXIAL", "100"),
            part("C3", "C0402", "100n"),
        ],
        "nets": [
            net("VIN5", "power", ["U1.3", "C1.1"]),
            net("3V3", "power", ["U1.2", "C2.1", "R1.1"]),
            net("3V3F", "power", ["R1.2", "C3.1"]),
            net("GND", "gnd", ["U1.1", "C1.2", "C2.2", "C3.2"]),
        ],
    })


def rc_spec(*, main_path: bool, extra: dict | None = None) -> PresentationSpec:
    payload = {
        "modules": [
            {"id": "pwr", "parts": ["U1", "C1", "C2"],
             "role": "regulator", "grammarRef": "ldo"},
            {"id": "rc", "parts": ["R1", "C3"],
             "role": "low-pass", "grammarRef": "rc-lowpass"},
        ],
        "flow": [{"from": "pwr", "to": "rc", "mainPath": main_path}],
        "portRoles": {"VIN5": "input", "3V3": "output", "3V3F": "output"},
    }
    payload.update(extra or {})
    return PresentationSpec.from_dict(payload)


# --- the hand-built page used for the checker half (no compiler involved) ---

RES_PROFILE = SymbolProfile(
    symbol_ref=RES, title="Resistor", body=(-10.0, -20.0, 10.0, 20.0),
    pins=[
        SymbolPin(number="1", tip=(0.0, 50.0), name="1", direction="up"),
        SymbolPin(number="2", tip=(0.0, -50.0), name="2", direction="down"),
    ],
)
PROFILES = {RES: RES_PROFILE}
FRAMES = {"A": (0.0, 0.0, 200.0, 200.0), "B": (300.0, 0.0, 500.0, 200.0)}


def two_part_circuit() -> CircuitSpec:
    return CircuitSpec.from_dict({
        "parts": [
            part("U1", RES, "10k"),
            part("U2", RES, "10k"),
        ],
        "nets": [net("VIN", "signal", ["U1.1", "U2.1"])],
    })


def two_part_spec(*, main_path: bool) -> PresentationSpec:
    payload = {
        "modules": [
            {"id": "A", "parts": ["U1"]},
            {"id": "B", "parts": ["U2"]},
        ],
        "grammarRef": "voltage-divider",
    }
    if main_path:
        payload["flow"] = [{"from": "A", "to": "B", "mainPath": True}]
    return PresentationSpec.from_dict(payload)


def two_part_page(*, segments=(), labels=()) -> PageLayoutPlan:
    """U1 in A, U2 in B (pin 1 tips at (50,100) / (350,100)); optional conductor."""
    return PageLayoutPlan(
        plan=LayoutPlan(
            source=LayoutSource(circuit_sha256=HASH, presentation_sha256=HASH),
            parts=[
                LayoutPart(part_id="U1", symbol_ref=RES, symbol_hash=HASH,
                           x=50.0, y=50.0),
                LayoutPart(part_id="U2", symbol_ref=RES, symbol_hash=HASH,
                           x=350.0, y=50.0),
            ],
            segments=list(segments),
            labels=list(labels),
        ),
        modules=[
            PageModule(id="A", parts=["U1"], frame=FRAMES["A"]),
            PageModule(id="B", parts=["U2"], frame=FRAMES["B"]),
        ],
        page_box=(-100.0, -100.0, 700.0, 400.0),
    )


def crossing_segment() -> LayoutSegment:
    """One conductor from U1's pin tip into U2's — the forbidden wire."""
    return LayoutSegment(
        net="VIN", points=[(50.0, 100.0), (250.0, 100.0), (350.0, 100.0)],
    )


def labels_in_both_frames() -> list[LayoutLabel]:
    return [
        LayoutLabel(net="VIN", text="VIN", x=50.0, y=100.0,
                    bbox=(40.0, 110.0, 60.0, 120.0)),
        LayoutLabel(net="VIN", text="VIN", x=350.0, y=100.0,
                    bbox=(340.0, 110.0, 360.0, 120.0)),
    ]


def kinds(page: PageLayoutPlan, spec: PresentationSpec) -> list[str]:
    result = check_page(page, two_part_circuit(), spec, PROFILES)
    return [item.kind for item in result.hard_violations]


# ------------------------------------------------- A: the compiler refuses


def test_a_legacy_rc_main_path_page_is_refused_before_any_geometry():
    """The reported shape: two modules + mainPath = zero candidates, named."""
    result = pc.compile_page(rc_circuit(), rc_spec(main_path=True), library(), PAGE)
    assert result.pages == []
    assert result.ranked == []
    # Refused before the variant search: nothing was built, so nothing "lost".
    assert result.rejected == []
    assert [item.category for item in result.failures] == [
        pc.FAILURE_PRESENTATION_POOR
    ], result.render_failures()
    subject = result.failures[0].subject
    assert subject == "presentationSpec.flow[pwr->rc]", subject
    action = result.failures[0].action
    assert "merge them into one module/island" in action, action
    assert "drop the mainPath mark" in action, action
    assert "跨岛 0 导线" in result.failures[0].detail


def test_the_same_rc_page_compiles_once_the_main_path_mark_is_dropped():
    """The negative control for A: an ordinary flow edge still draws a page."""
    result = pc.compile_page(rc_circuit(), rc_spec(main_path=False), library(), PAGE)
    assert result.pages, result.render_failures()
    assert result.failures == []
    # ... and the page it drew contains no cross-module conductor.
    for page in result.pages:
        frames = {module.id: module.frame for module in page.modules}
        assert readability._cross_module_wires(page.plan, frames) == []


def test_an_ordinary_flow_edge_is_not_refused():
    """A flow edge with mainPath=False is a reading aid, not a wire request."""
    result = pc.compile_page(rc_circuit(), rc_spec(main_path=False), library(), PAGE)
    assert result.pages
    assert all("mainPath" not in item.detail for item in result.failures)


def test_an_intra_island_main_paths_chain_is_not_the_page_field():
    """``mainPaths[]`` is the in-module chain (700H) and is not refused here."""
    spec = rc_spec(
        main_path=False,
        extra={"mainPaths": [{
            "id": "filter",
            "chain": ["net:3V3", "part:R1", "net:3V3F"],
        }]},
    )
    assert [path.id for path in spec.main_paths] == ["filter"]
    result = pc.compile_page(rc_circuit(), spec, library(), PAGE)
    assert result.pages, result.render_failures()


# ------------------------------------------------- B: the checker refuses


def test_a_hand_built_cross_island_wire_is_refused_without_any_mark():
    """No mainPath in the spec at all: the conductor itself is the violation."""
    found = kinds(two_part_page(segments=[crossing_segment()]),
                  two_part_spec(main_path=False))
    assert KIND_CROSS_MODULE_WIRE in found, found
    # It is the geometry rule that fired, not the declaration rule.
    assert KIND_CROSS_ISLAND_MAIN_PATH not in found, found


def test_the_cross_module_wire_names_the_segment_and_both_modules():
    page = two_part_page(segments=[crossing_segment()])
    result = check_page(page, two_part_circuit(),
                        two_part_spec(main_path=False), PROFILES)
    found = [item for item in result.hard_violations
             if item.kind == KIND_CROSS_MODULE_WIRE]
    assert len(found) == 1, [item.render() for item in found]
    objects = found[0].objects
    assert objects == ("segments[0]", "pageLayout.modules[A]",
                       "pageLayout.modules[B]"), objects
    assert "VIN" in found[0].evidence and "islands" in found[0].evidence


def test_a_main_path_mark_is_refused_even_when_both_ends_are_labelled():
    """The declaration is the defect: a fully labelled page does not save it."""
    spec = two_part_spec(main_path=True)
    found = kinds(two_part_page(labels=labels_in_both_frames()), spec)
    assert KIND_CROSS_ISLAND_MAIN_PATH in found, found
    assert KIND_CROSS_MODULE_WIRE not in found, found


def test_a_marked_edge_with_a_conductor_reports_both_contracts_independently():
    """Two sentences: the mark is refused, and the drawn conductor is refused."""
    found = kinds(
        two_part_page(segments=[crossing_segment()],
                      labels=labels_in_both_frames()),
        two_part_spec(main_path=True),
    )
    assert KIND_CROSS_ISLAND_MAIN_PATH in found, found
    assert KIND_CROSS_MODULE_WIRE in found, found


def test_two_labelled_islands_with_no_conductor_still_pass():
    """The negative control for B: the legal boundary is untouched."""
    result = check_page(
        two_part_page(labels=labels_in_both_frames()),
        two_part_circuit(), two_part_spec(main_path=False), PROFILES,
    )
    assert result.hard_violations == [], [item.render()
                                          for item in result.hard_violations]


def test_a_local_net_inside_one_frame_is_not_a_cross_island_wire():
    """A wire that stays inside one module is not a cross-island conductor."""
    page = two_part_page(segments=[
        LayoutSegment(net="VIN", points=[(50.0, 100.0), (50.0, 150.0)]),
    ])
    result = check_page(page, two_part_circuit(),
                        two_part_spec(main_path=False), PROFILES)
    found = [item for item in result.hard_violations
             if item.kind == KIND_CROSS_MODULE_WIRE]
    assert found == [], [item.render() for item in found]
