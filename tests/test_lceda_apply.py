"""Fake-runner acceptance for the controlled official-CLI write transport.

Nothing here contacts an editor: every test drives ``LcedaApplier`` through an
injected runner that emulates the host's answer from the closed snippet it was
handed.  What is being pinned is the executor's own contract — zero spawn on a
refusal, the identity guard inside every write, parts before wires, a pin
read-back that stops the run, a timeout that stays "unknown", and a save only when
the caller asked.
"""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any

import pytest

from boardwise.core.changeplan import (
    ChangePlan,
    PlanAttributeMove,
    PlanChange,
    PlanDrawBaseline,
    PlanDrawFlag,
    PlanDrawPart,
    PlanDrawPin,
    PlanDrawWire,
)
from boardwise.engines import lcedaapply as m

PROJECT = "1ea6af15c2b1bd8132b46a0648d4e149ced21066c4a6650bbffd40dc5e286a5b"
PAGE = "doorlock-flyback-page"

FORBIDDEN_IN_SOURCE = (
    "eval",
    "Function",
    "saveFile",
    "sys_FileManager",
    "import(",
    "require(",
    "open(",
    "window.",
    "XMLHttpRequest",
    "fetch(",
)

MINIMAL_PARAMS: dict[str, dict[str, Any]] = {
    m.ACTION_DOC_LIST: {},
    m.ACTION_DOC_OPEN: {"pageUuid": PAGE},
    m.ACTION_DOC_NEW: {"name": "boardwise"},
    m.ACTION_PLACE_COMPONENT: {
        "x": 100.0, "y": 200.0, "rotation": 0.0, "mirror": False,
        "designator": "U1", "lcsc": "C2286",
    },
    m.ACTION_PLACE_WIRE: {"points": [0.0, 0.0, 10.0, 0.0], "net": "VIN"},
    m.ACTION_PLACE_POWER: {
        "kind": "Ground", "net": "GND", "x": 10.0, "y": 20.0, "rotation": 0.0, "mirror": False,
    },
    m.ACTION_PLACE_NETLABEL: {"net": "VIN", "x": 10.0, "y": 20.0},
    m.ACTION_DOC_SAVE: {},
    m.ACTION_COMPONENT_PINS: {"primitiveId": "prim-1"},
    m.ACTION_GEOMETRY: {},
    m.ACTION_READBACK: {"kind": "component", "primitiveId": "prim-1"},
}


def _action_of(source: str) -> str:
    """Which closed action produced this snippet (markers, not parsing)."""
    if "createSchematicPage" in source:
        return m.ACTION_DOC_NEW
    if "createNetFlag" in source:
        return m.ACTION_PLACE_POWER
    if "createNetLabel" in source:
        return m.ACTION_PLACE_NETLABEL
    if "sch_PrimitiveWire.create" in source:
        return m.ACTION_PLACE_WIRE
    if "sch_PrimitiveComponent.create(" in source:
        return m.ACTION_PLACE_COMPONENT
    if "getAllPinsByPrimitiveId" in source:
        return m.ACTION_COMPONENT_PINS
    if "sch_Document.save" in source:
        return m.ACTION_DOC_SAVE
    if "getAllPrimitiveId" in source:
        return m.ACTION_GEOMETRY
    if "const __bwNamespace" in source:
        return m.ACTION_READBACK
    if "openDocument" in source:
        return m.ACTION_DOC_OPEN
    if "getAllSchematicsInfo" in source:
        return m.ACTION_DOC_LIST
    raise AssertionError("the snippet names no closed action")


def _literal_after(source: str, prefix: str) -> Any:
    for line in source.splitlines():
        if line.startswith(prefix):
            return json.loads(line[len(prefix):].rstrip().rstrip(";"))
    raise AssertionError(f"the snippet carries no {prefix!r} line")


class FakeHost:
    """A host that answers from the snippet's own literals.

    It emulates only what the executor's contract depends on: the identity guard
    the snippet performs before its write, the ids a creation returns, and the pin
    rows a read-back returns.  Every call is recorded so the test can assert the
    *order*.
    """

    def __init__(
        self,
        *,
        project_uuid: str = PROJECT,
        page_uuid: str = PAGE,
        pins: dict[str, list[dict[str, Any]]] | None = None,
        raise_on: str | None = None,
        mode: str = "ok",
        lcsc_hit: dict[str, Any] | None = None,
        geometry: dict[str, Any] | None = None,
    ) -> None:
        self.project_uuid = project_uuid
        self.page_uuid = page_uuid
        self.pins = pins or {}
        self.raise_on = raise_on
        self.mode = mode
        #: What `lib_Device.getByLcscIds` answers for the one LCSC this part
        #: names.  The measured V4 shape is ONE item with `uuid` and
        #: `libraryUuid`; a hit without `libraryUuid` is exactly the shape that
        #: must never be accepted (evidence/lceda-apply/device-search-shape.json).
        self.lcsc_hit = lcsc_hit
        #: What ``sch.geometry`` answers; ``None`` is this transport's own
        #: ``sections`` shape (the real snippet's answer).
        self.geometry = geometry
        self.lcsc_calls: list[Any] = []
        self.calls: list[str] = []
        self.params: list[dict[str, Any]] = []
        self.created: list[tuple[str, dict[str, Any]]] = []
        self._next = 0

    # -- the runner interface ------------------------------------------------

    def __call__(self, argv: list[str], timeout: float) -> subprocess.CompletedProcess[bytes]:
        source = argv[argv.index("--code") + 1]
        action = _action_of(source)
        params = _literal_after(source, m.PARAMS_PREFIX)
        self.calls.append(action)
        self.params.append(params)
        if self.raise_on == action:
            raise subprocess.TimeoutExpired(argv, timeout)
        if self.mode == "not-json":
            return subprocess.CompletedProcess(argv, 0, b"<html>not json</html>", b"")
        if self.mode == "ok-false":
            return subprocess.CompletedProcess(
                argv, 0,
                json.dumps({"ok": False, "error": {"code": "HOST_REFUSED", "message": "no"}})
                .encode(),
                b"",
            )
        value = self._value(action, source, params)
        return subprocess.CompletedProcess(argv, 0, json.dumps({"ok": True, "value": value}).encode(), b"")

    # -- the emulated host ---------------------------------------------------

    def _identity(self) -> dict[str, Any]:
        return {
            "projectUuid": self.project_uuid,
            "pageUuid": self.page_uuid,
            "documentUuid": "doc-1",
            "documentType": 1,
        }

    def _value(
        self, action: str, source: str, params: dict[str, Any],
    ) -> dict[str, Any]:
        expected = _literal_after(source, "const __bwExpected = ")
        refused = expected.get("projectUuid") != self.project_uuid
        if action not in m.PROJECT_SCOPED:
            refused = refused or expected.get("pageUuid") != self.page_uuid
        if refused:
            return {
                "identity": self._identity(),
                "refusal": {
                    "code": "PAGE_MISMATCH",
                    "message": "the focused page is not the authorised page",
                    "detail": {"expected": expected, "actual": self._identity()},
                },
                "payload": None,
            }

        if action == m.ACTION_PLACE_COMPONENT:
            self._next += 1
            device = {"uuid": "dev", "libraryUuid": "lib"}
            if not params.get("deviceUuid"):
                # The snippet's LCSC branch: it must resolve through the
                # measured `getByLcscIds([lcsc])`, whose items carry BOTH uuids.
                assert "searchByProperties" not in source, (
                    "searchByProperties returned a device without a libraryUuid; it is not "
                    "the device resolver"
                )
                lookup = _lcsc_argument(source)
                self.lcsc_calls.append(lookup)
                hit = self.lcsc_hit if self.lcsc_hit is not None else {
                    "uuid": "dev-uuid-1", "libraryUuid": "lib-uuid-1", "name": "LM2596",
                }
                guarded = "!__bwFirst.libraryUuid" in source and "!__bwFirst.uuid" in source
                if guarded and not (hit.get("uuid") and hit.get("libraryUuid")):
                    return {
                        "identity": self._identity(),
                        "refusal": {
                            "code": "DEVICE_NOT_FOUND",
                            "message": f"LCSC {params.get('lcsc')} did not answer both uuids",
                            "detail": {"lcsc": params.get("lcsc")},
                        },
                        "payload": None,
                    }
                device = {
                    "uuid": hit.get("uuid") or "", "libraryUuid": hit.get("libraryUuid") or "",
                    "resolvedBy": "lcsc",
                }
            uuid = f"component-{self._next}"
            self.created.append(("component", {**params, "device": device}))
            return {"identity": self._identity(), "refusal": None, "payload": {
                "uuid": uuid, "device": device,
                "designator": params.get("designator"), "created": True, "writeError": None,
            }}

        if action == m.ACTION_PLACE_WIRE:
            self._next += 1
            uuid = f"wire-{self._next}"
            self.created.append(("wire", params))
            return {"identity": self._identity(), "refusal": None, "payload": {
                "uuid": uuid, "net": params.get("net"), "points": params.get("points"),
                "created": True, "writeError": None,
            }}

        if action == m.ACTION_PLACE_POWER:
            self._next += 1
            uuid = f"flag-{self._next}"
            self.created.append(("power", params))
            return {"identity": self._identity(), "refusal": None, "payload": {
                "uuid": uuid, "kind": params.get("kind"), "net": params.get("net"),
                "created": True, "writeError": None,
            }}

        if action == m.ACTION_PLACE_NETLABEL:
            self._next += 1
            uuid = f"label-{self._next}"
            self.created.append(("netlabel", params))
            return {"identity": self._identity(), "refusal": None, "payload": {
                "uuid": uuid, "net": params.get("net"), "created": True, "writeError": None,
            }}

        if action == m.ACTION_COMPONENT_PINS:
            rows = self.pins.get(str(params.get("primitiveId")))
            if rows is None:
                rows = self.pins.get("*", [])
            return {"identity": self._identity(), "refusal": None, "payload": {
                "primitiveId": params.get("primitiveId"), "returned": len(rows), "pins": rows,
            }}

        if action == m.ACTION_DOC_SAVE:
            return {"identity": self._identity(), "refusal": None, "payload": {
                "saved": True, "hostAnswer": True, "threw": None,
            }}

        if action == m.ACTION_DOC_NEW:
            return {"identity": self._identity(), "refusal": None, "payload": {
                "schematicUuid": "sch-1", "pageUuid": "page-new", "focused": True,
                "writeError": None,
            }}

        if action == m.ACTION_DOC_OPEN:
            return {"identity": self._identity(), "refusal": None, "payload": {
                "pageUuid": params.get("pageUuid"), "focused": True, "writeError": None,
            }}

        if action == m.ACTION_DOC_LIST:
            return {"identity": self._identity(), "refusal": None, "payload": {
                "projectUuid": self.project_uuid, "pageUuid": self.page_uuid,
                "schematics": [{"uuid": "sch-1", "name": "sheet", "itemType": "schematic"}],
                "count": 1,
            }}

        if action == m.ACTION_READBACK:
            return {"identity": self._identity(), "refusal": None, "payload": {
                "kind": params.get("kind"), "primitiveId": params.get("primitiveId"),
                "found": False, "state": None, "readError": "emulated: no primitive",
            }}

        if action == m.ACTION_GEOMETRY:
            payload = self.geometry if self.geometry is not None else {
                "pageUuid": self.page_uuid,
                "sections": {
                    "sch_PrimitiveComponent": {"available": True, "items": []},
                    "sch_PrimitiveWire": {"available": True, "items": []},
                },
            }
            return {"identity": self._identity(), "refusal": None, "payload": payload}

        raise AssertionError(f"the fake host does not answer {action}")


def make_plan(
    *,
    page_uuid: str = PAGE,
    pins: list[PlanDrawPin] | None = None,
    wire: bool = True,
    flag: bool = True,
    attribute_moves: list[PlanAttributeMove] | None = None,
    value_key: str = "",
    value_visible: bool = True,
    part_x: float = 100.0,
) -> ChangePlan:
    part = PlanDrawPart(
        spec_id="U1", designator="U1", prefix="U", lcsc="C2286", value="LM2596",
        value_key=value_key, value_visible=value_visible,
        symbol_ref="regulator", x=part_x, y=100.0, rotation=0.0, mirror=False,
        pins=pins if pins is not None else [
            PlanDrawPin(number="1", dx=0.0, dy=0.0),
            PlanDrawPin(number="2", dx=10.0, dy=0.0),
        ],
    )
    change = PlanChange(
        kind="draw-module",
        draw_parts=[part],
        draw_wires=[PlanDrawWire(net="VIN", points=[(100.0, 100.0), (120.0, 100.0)],
                                 from_pin="U1.1")] if wire else [],
        draw_flags=[PlanDrawFlag(net="GND", kind="Ground", symbol_ref="gnd", x=110.0,
                                 y=110.0, on_pin="U1.2")] if flag else [],
        draw_baseline=PlanDrawBaseline(page_uuid=page_uuid),
        attribute_moves=attribute_moves or [],
    )
    return ChangePlan(change=change)


def applier(host: FakeHost, *, page: str = PAGE) -> m.LcedaApplier:
    return m.LcedaApplier(
        "C:/fake/lceda-pro.exe", "session-1",
        expected_project_uuid=PROJECT, expected_page_uuid=page, runner=host,
    )


def matching_pins() -> dict[str, list[dict[str, Any]]]:
    rows = [{"PinNumber": "1", "X": 100.0, "Y": 100.0},
            {"PinNumber": "2", "X": 110.0, "Y": 100.0}]
    return {"*": rows, "component-1": rows}


# ---------------------------------------------------------------------------
# 1. closed action set / zero spawn
# ---------------------------------------------------------------------------

def test_action_outside_the_closed_set_raises_before_spawn() -> None:
    host = FakeHost()
    with pytest.raises(m.LcedaApplyNotImplemented) as caught:
        applier(host).call("sch.delete_component", {"primitiveId": "x"})
    assert caught.value.code == "NOT_IMPLEMENTED"
    assert "sch.place_component" in caught.value.detail["supported"]
    assert host.calls == []

    with pytest.raises(m.LcedaApplyNotImplemented):
        m.build_source(
            "sys.run_script", {}, expected_project_uuid=PROJECT, expected_page_uuid=PAGE,
        )


@pytest.mark.parametrize(
    ("action", "params"),
    [
        (m.ACTION_PLACE_WIRE, {"points": [0.0, 0.0], "net": "VIN"}),
        (m.ACTION_PLACE_WIRE, {"points": [0, 0, 10], "net": "VIN"}),
        (m.ACTION_PLACE_COMPONENT, {"x": "left", "y": 0, "lcsc": "C1"}),
        (m.ACTION_PLACE_COMPONENT, {"x": 0, "y": 0, "deviceUuid": "dev"}),
        (m.ACTION_PLACE_COMPONENT, {"x": 0, "y": 0}),
        (m.ACTION_PLACE_POWER, {"kind": "Signal", "net": "GND", "x": 0, "y": 0}),
        (m.ACTION_PLACE_NETLABEL, {"net": "  ", "x": 0, "y": 0}),
        (m.ACTION_COMPONENT_PINS, {"primitiveId": ""}),
        (m.ACTION_READBACK, {"kind": "component", "primitiveId": "p", "extra": 1}),
        (m.ACTION_DOC_SAVE, {"force": True}),
    ],
)
def test_invalid_params_are_refused_with_zero_spawn(action: str, params: dict[str, Any]) -> None:
    host = FakeHost()
    with pytest.raises(m.LcedaApplyError) as caught:
        applier(host).call(action, params)
    assert caught.value.code in ("INVALID_PARAMS",)
    assert host.calls == []


# ---------------------------------------------------------------------------
# 2. identity guard
# ---------------------------------------------------------------------------

def test_project_or_page_mismatch_is_refused_with_zero_write() -> None:
    host = FakeHost(page_uuid="another-page")
    receipt = applier(host).call(
        m.ACTION_PLACE_COMPONENT, MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT],
    )
    assert receipt["outcome"] == "refused"
    assert receipt["error"]["code"] == "PAGE_MISMATCH"
    assert receipt["wrote"] is False
    assert host.created == []
    # the identity read did happen: a refusal is a reading, not a skipped call
    assert receipt["invocation"]["attempted"] is True
    assert receipt["identity"]["pageUuid"] == "another-page"

    host = FakeHost(project_uuid="another-project")
    receipt = applier(host).call(m.ACTION_PLACE_WIRE, MINIMAL_PARAMS[m.ACTION_PLACE_WIRE])
    assert receipt["outcome"] == "refused"
    assert receipt["error"]["code"] == "PAGE_MISMATCH"
    assert host.created == []


IDENTITY = {
    "projectUuid": PROJECT, "pageUuid": PAGE, "documentUuid": "doc-1", "documentType": 1,
}


def _fixed_envelope(value: dict[str, Any]):
    """A host that answers one fixed ``value`` whatever snippet it was handed.

    Not an editor emulation: the finding is precisely that a host can answer
    ``ok`` with an identity that contradicts the authorisation, so the
    executor's own check has to be what fails — not the snippet's guard.
    """

    class Host:
        def __init__(self) -> None:
            self.calls: list[str] = []

        def __call__(
            self, argv: list[str], timeout: float,
        ) -> subprocess.CompletedProcess[bytes]:
            self.calls.append(_action_of(argv[argv.index("--code") + 1]))
            return subprocess.CompletedProcess(
                argv, 0, json.dumps({"ok": True, "value": value}).encode(), b"",
            )

    return Host()


def _fixed_applier(value: dict[str, Any]) -> tuple[Any, m.LcedaApplier]:
    host = _fixed_envelope(value)
    return host, m.LcedaApplier(
        "C:/fake/lceda-pro.exe", "session-1",
        expected_project_uuid=PROJECT, expected_page_uuid=PAGE, runner=host,
    )


def test_a_contradicting_host_identity_is_never_a_success() -> None:
    host, applier_ = _fixed_applier({
        "identity": {**IDENTITY, "pageUuid": "another-page"},
        "refusal": None,
        "payload": {"uuid": "component-1", "created": True, "writeError": None},
    })
    receipt = applier_.call(
        m.ACTION_PLACE_COMPONENT, MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT],
    )
    assert receipt["outcome"] == "unknown"        # not "ok"
    assert receipt["wrote"] is None               # not True: nothing is proven
    assert receipt["error"]["code"] == "TARGET_MISMATCH"
    assert receipt["error"]["detail"]["field"] == "pageUuid"
    assert receipt["error"]["detail"]["expected"] == PAGE
    assert receipt["error"]["detail"]["actual"] == "another-page"
    # the identity the host did return stays in the receipt as evidence
    assert receipt["identity"]["pageUuid"] == "another-page"
    assert host.calls == [m.ACTION_PLACE_COMPONENT]


def test_an_absent_host_identity_is_never_a_success() -> None:
    host, applier_ = _fixed_applier({
        "refusal": None,
        "payload": {"uuid": "component-1", "created": True, "writeError": None},
    })
    receipt = applier_.call(
        m.ACTION_PLACE_COMPONENT, MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT],
    )
    assert receipt["outcome"] == "unknown"
    assert receipt["wrote"] is None
    assert receipt["error"]["code"] == "IDENTITY_UNREADABLE"
    assert receipt["identity"] is None
    assert host.calls == [m.ACTION_PLACE_COMPONENT]


def test_a_plan_stops_at_the_first_write_when_the_identity_contradicts() -> None:
    host, applier_ = _fixed_applier({
        "identity": {**IDENTITY, "pageUuid": "another-page"},
        "refusal": None,
        "payload": {"uuid": "component-1", "created": True, "writeError": None},
    })
    report = applier_.execute_plan(make_plan())
    assert report["outcome"] == "stopped"
    assert report["stopped"]["stage"] == "parts"
    assert host.calls == [m.ACTION_PLACE_COMPONENT]
    assert [receipt["wrote"] for receipt in report["receipts"]] == [None]


def test_a_read_in_another_project_is_an_error_not_a_success() -> None:
    host, applier_ = _fixed_applier({
        "identity": {**IDENTITY, "projectUuid": "another-project"},
        "refusal": None,
        "payload": {"schematics": [], "count": 0},
    })
    receipt = applier_.call(m.ACTION_DOC_LIST, {})
    assert receipt["outcome"] == "error"
    assert receipt["wrote"] is False
    assert receipt["error"]["code"] == "TARGET_MISMATCH"
    assert receipt["error"]["detail"]["field"] == "projectUuid"


def test_a_project_scoped_read_does_not_require_the_focused_page() -> None:
    # doc.list is the project-level read: its identity may carry no page at all
    # (a PCB, or nothing focused, is still the same project), so demanding one
    # would refuse a legitimate call.  The page requirement is page-scoped only.
    host, applier_ = _fixed_applier({
        "identity": {**IDENTITY, "pageUuid": None, "documentUuid": None,
                     "documentType": 3},
        "refusal": None,
        "payload": {"schematics": [], "count": 0},
    })
    receipt = applier_.call(m.ACTION_DOC_LIST, {})
    assert receipt["outcome"] == "ok", receipt["error"]
    assert receipt["wrote"] is False


def test_doc_open_checks_the_project_not_the_page_it_switches_away_from() -> None:
    # Focussing inside the authorised project is what the action is *for*: the
    # page identity read before the open is by definition the old page, so
    # comparing it with the requested page would refuse every real call.
    host, applier_ = _fixed_applier({
        "identity": {**IDENTITY, "pageUuid": "previous-page"},
        "refusal": None,
        "payload": {"pageUuid": PAGE, "focused": True, "writeError": None},
    })
    receipt = applier_.call(m.ACTION_DOC_OPEN, {"pageUuid": PAGE})
    assert receipt["outcome"] == "ok", receipt["error"]
    assert receipt["wrote"] is False


def test_doc_open_in_another_project_is_not_a_success() -> None:
    host, applier_ = _fixed_applier({
        "identity": {**IDENTITY, "projectUuid": "another-project"},
        "refusal": None,
        "payload": {"pageUuid": PAGE, "focused": True, "writeError": None},
    })
    receipt = applier_.call(m.ACTION_DOC_OPEN, {"pageUuid": PAGE})
    assert receipt["outcome"] == "error"
    assert receipt["wrote"] is False
    assert receipt["error"]["code"] == "TARGET_MISMATCH"


def test_doc_open_that_focused_a_different_page_is_unconfirmed() -> None:
    host, applier_ = _fixed_applier({
        "identity": IDENTITY,
        "refusal": None,
        "payload": {"pageUuid": "some-other-page", "focused": True, "writeError": None},
    })
    receipt = applier_.call(m.ACTION_DOC_OPEN, {"pageUuid": PAGE})
    assert receipt["outcome"] == "unknown"
    assert receipt["wrote"] is False
    assert receipt["error"]["code"] == "FOCUS_UNCONFIRMED"
    assert receipt["error"]["detail"]["requested"] == PAGE
    assert receipt["error"]["detail"]["pageUuid"] == "some-other-page"


def test_every_write_source_carries_the_page_identity_guard() -> None:
    for action in sorted(m.WRITE_ACTIONS):
        source = m.build_source(
            action, MINIMAL_PARAMS[action],
            expected_project_uuid=PROJECT,
            expected_page_uuid=PAGE if action in m.PAGE_SCOPED else None,
        )
        assert "const __bwExpected = " in source
        assert "dmt_Project.getCurrentProjectInfo" in source
        assert "dmt_Schematic.getCurrentSchematicPageInfo" in source
        if action in m.PAGE_SCOPED:
            assert "__bwIdentity.pageUuid !== __bwExpected.pageUuid" in source
            assert "__bwIdentity.projectUuid !== __bwExpected.projectUuid" in source
            guard_at = source.index("__bwRefusal")
            write_at = source.index("const __bwParams")
            assert guard_at < write_at, "the identity guard must precede the params literal"
        # the expected page UUID is only ever the applier's own
        assert json.loads(source.split("const __bwExpected = ", 1)[1].split(";", 1)[0]) == {
            "projectUuid": PROJECT,
            "pageUuid": PAGE if action in m.PAGE_SCOPED else None,
        }


def test_sources_are_closed_and_carry_no_authorised_side_effects() -> None:
    for action in sorted(m.ACTIONS):
        source = m.build_source(
            action, MINIMAL_PARAMS[action],
            expected_project_uuid=PROJECT, expected_page_uuid=PAGE,
        )
        for forbidden in FORBIDDEN_IN_SOURCE:
            assert forbidden not in source, f"{action} contains {forbidden!r}"
        assert ("openDocument" in source) == (action in (m.ACTION_DOC_NEW, m.ACTION_DOC_OPEN))
        assert ("createSchematicPage" in source) == (action == m.ACTION_DOC_NEW)
        # the only caller data in the body is one JSON literal
        literal = _literal_after(source, m.PARAMS_PREFIX)
        assert isinstance(literal, dict)


def test_caller_text_is_a_json_data_literal_not_code() -> None:
    hostile = 'X1"); globalThis.__bwPwned = true; //'
    source = m.build_source(
        m.ACTION_PLACE_COMPONENT,
        {**MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT], "designator": hostile},
        expected_project_uuid=PROJECT, expected_page_uuid=PAGE,
    )
    literal = _literal_after(source, m.PARAMS_PREFIX)
    assert literal["designator"] == hostile
    # the hostile text lives on the params line only, as one JSON value
    carrying = [line for line in source.splitlines() if "globalThis.__bwPwned" in line]
    assert len(carrying) == 1
    assert carrying[0].startswith(m.PARAMS_PREFIX)


def _lcsc_argument(source: str) -> Any:
    """The literal the snippet hands `getByLcscIds` — the call itself, not a shape."""
    marker = "getByLcscIds("
    start = source.index(marker) + len(marker)
    return json.loads(source[start:source.index(")", start)])


def test_lcsc_resolves_through_get_by_lcsc_ids_with_both_uuids() -> None:
    host = FakeHost(pins=matching_pins())
    report = applier(host).execute_plan(make_plan())
    assert report["outcome"] == "ok", report["stopped"]
    # exactly one call, exactly [lcsc] — the measured production signature
    assert host.lcsc_calls == [["C2286"]]
    device = report["receipts"][0]["payload"]["device"]
    assert device == {"uuid": "dev-uuid-1", "libraryUuid": "lib-uuid-1", "resolvedBy": "lcsc"}
    source = m.build_source(
        m.ACTION_PLACE_COMPONENT, MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT],
        expected_project_uuid=PROJECT, expected_page_uuid=PAGE,
    )
    assert "getByLcscIds(" in source
    assert "searchByProperties" not in source
    # the two-uuid acceptance is a hard condition, not a comment
    assert "!__bwFirst.uuid" in source
    assert "!__bwFirst.libraryUuid" in source


def test_lcsc_hit_without_library_uuid_is_never_a_success() -> None:
    # The measured V4 shape: one hit, a device uuid, no libraryUuid anywhere.
    host = FakeHost(lcsc_hit={"uuid": "b948db0000000000000000000000"})
    receipt = applier(host).call(m.ACTION_PLACE_COMPONENT, {
        "x": 100.0, "y": 100.0, "lcsc": "C25804",
    })
    assert receipt["outcome"] == "refused"
    assert receipt["error"]["code"] == "DEVICE_NOT_FOUND"
    assert receipt["wrote"] is False
    assert host.lcsc_calls == [["C25804"]]
    assert host.created == []          # no placement was attempted



def test_parts_then_pins_then_wires_then_flags() -> None:
    host = FakeHost(pins=matching_pins())
    report = applier(host).execute_plan(make_plan())
    assert report["outcome"] == "ok", report["stopped"]
    assert host.calls == [
        m.ACTION_PLACE_COMPONENT,
        m.ACTION_COMPONENT_PINS,
        m.ACTION_PLACE_WIRE,
        m.ACTION_PLACE_POWER,
    ]
    assert report["stages"][0]["stage"] == "parts"
    assert report["stages"][1]["stage"] == "pin-readback"
    assert report["verification"]["pins"][0]["maxDelta"] == 0.0
    assert report["save"]["performed"] is False
    assert m.ACTION_DOC_SAVE not in host.calls


def test_pin_readback_disagreement_stops_before_any_wire() -> None:
    host = FakeHost(pins={"*": [
        {"PinNumber": "1", "X": 100.0, "Y": 100.0},
        {"PinNumber": "2", "X": 150.0, "Y": 100.0},   # 40 off the planned 110
    ]})
    report = applier(host).execute_plan(make_plan())
    assert report["outcome"] == "stopped"
    assert report["stopped"]["stage"] == "pin-readback"
    assert report["stopped"]["error"]["code"] == "PIN_MISMATCH"
    assert "pin 2" in report["stopped"]["reason"]
    assert m.ACTION_PLACE_WIRE not in host.calls
    assert [kind for kind, _ in host.created] == ["component"]


def test_missing_pin_in_readback_stops_too() -> None:
    host = FakeHost(pins={"*": [{"PinNumber": "1", "X": 100.0, "Y": 100.0}]})
    report = applier(host).execute_plan(make_plan())
    assert report["outcome"] == "stopped"
    assert report["stopped"]["stage"] == "pin-readback"
    assert m.ACTION_PLACE_WIRE not in host.calls


def _pins_stop(readback: dict[str, list[dict[str, Any]]], **plan_kwargs: Any) -> Any:
    host = FakeHost(pins=readback)
    report = applier(host).execute_plan(make_plan(**plan_kwargs))
    assert report["outcome"] == "stopped"
    assert report["stopped"]["stage"] == "pin-readback"
    assert report["stopped"]["error"]["code"] == "PIN_MISMATCH"
    assert m.ACTION_PLACE_WIRE not in host.calls
    return report


def test_an_extra_returned_pin_is_a_pin_mismatch() -> None:
    rows = [*matching_pins()["*"], {"PinNumber": "7", "X": 500.0, "Y": 500.0}]
    report = _pins_stop({"*": rows})
    assert "returned 3 pins for 2" in report["stopped"]["reason"]


def test_a_pin_number_returned_twice_is_a_pin_mismatch() -> None:
    rows = [{"PinNumber": "1", "X": 100.0, "Y": 100.0},
            {"PinNumber": "1", "X": 100.0, "Y": 100.0}]
    report = _pins_stop({"*": rows})
    assert "more than once" in report["stopped"]["reason"]


def test_fewer_returned_pins_than_planned_is_a_pin_mismatch() -> None:
    report = _pins_stop({"*": [{"PinNumber": "1", "X": 100.0, "Y": 100.0}]})
    assert "returned 1 pins for 2" in report["stopped"]["reason"]


def test_a_pin_row_without_a_number_is_a_pin_mismatch() -> None:
    rows = [{"X": 100.0, "Y": 100.0},
            {"PinNumber": "2", "X": 110.0, "Y": 100.0}]
    report = _pins_stop({"*": rows})
    assert "carries no pin number" in report["stopped"]["reason"]


def test_a_pin_number_the_plan_does_not_place_is_a_pin_mismatch() -> None:
    rows = [{"PinNumber": "1", "X": 100.0, "Y": 100.0},
            {"PinNumber": "2", "X": 110.0, "Y": 100.0}]
    plan_pins = [PlanDrawPin(number="1", dx=0.0, dy=0.0),
                 PlanDrawPin(number="9", dx=10.0, dy=0.0)]
    report = _pins_stop({"*": rows}, pins=plan_pins)
    assert "does not place" in report["stopped"]["reason"]


@pytest.mark.parametrize("coordinate", [float("nan"), float("inf"), float("-inf")])
def test_a_non_finite_returned_coordinate_is_a_pin_mismatch(coordinate) -> None:
    rows = [{"PinNumber": "1", "X": coordinate, "Y": 100.0},
            {"PinNumber": "2", "X": 110.0, "Y": 100.0}]
    report = _pins_stop({"*": rows})
    assert "non-finite" in report["stopped"]["reason"]
    assert report["verification"]["pins"][0]["maxDelta"] is None


def test_a_non_finite_planned_coordinate_is_a_pin_mismatch() -> None:
    # A finite plan pose plus a finite offset can still overflow to +inf: the
    # plan states x=1e308 and pin 2 sits 1e308 further, so its expected x is inf.
    # ``inf > 2.5`` happens to be True but ``NaN > 2.5`` is False, so the
    # tolerance comparison cannot be what decides this — finiteness is checked
    # on both ends before any delta exists.
    overflow = 1e308
    plan_pins = [PlanDrawPin(number="1", dx=0.0, dy=0.0),
                 PlanDrawPin(number="2", dx=overflow, dy=0.0)]
    rows = [{"PinNumber": "1", "X": overflow, "Y": 100.0},
            {"PinNumber": "2", "X": 110.0, "Y": 100.0}]
    report = _pins_stop({"*": rows}, pins=plan_pins, part_x=overflow)
    assert "not finite" in report["stopped"]["reason"]


def test_save_is_opt_in() -> None:
    host = FakeHost(pins=matching_pins())
    report = applier(host).execute_plan(make_plan(), save=True)
    assert report["outcome"] == "ok", report["stopped"]
    assert host.calls[-1] == m.ACTION_DOC_SAVE
    assert host.calls.count(m.ACTION_DOC_SAVE) == 1
    assert report["save"]["performed"] is True
    assert report["save"]["receipt"]["payload"]["saved"] is True


def test_plan_bound_to_another_page_is_refused_before_spawn() -> None:
    host = FakeHost()
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(make_plan(page_uuid="other-page"))
    assert caught.value.code == "PAGE_MISMATCH"
    assert host.calls == []


def test_attribute_moves_are_named_not_implemented() -> None:
    host = FakeHost()
    plan = make_plan(attribute_moves=[
        PlanAttributeMove(owner_kind="part", spec_id="U1", role="reference", x=1.0),
    ])
    with pytest.raises(m.LcedaApplyNotImplemented) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "NOT_IMPLEMENTED"
    assert "attribute" in caught.value.message
    assert host.calls == []


@pytest.mark.parametrize("claims", [
    {"value_key": "Value"},                      # 055 G2: write the value there
    {"value_visible": False},                    # 532: suppress the value row
    {"value_key": "Value", "value_visible": False},
])
def test_a_plan_that_claims_a_value_write_is_named_not_implemented(claims) -> None:
    # The transport places parts, wires and flags only: a valueKey/valueVisible
    # claim would be dropped silently, leaving the page showing a value the plan
    # never claimed.  Refused before any process exists, by name.
    host = FakeHost()
    with pytest.raises(m.LcedaApplyNotImplemented) as caught:
        applier(host).execute_plan(make_plan(**claims))
    assert caught.value.code == "NOT_IMPLEMENTED"
    assert "value" in caught.value.message
    assert caught.value.detail["designators"] == ["U1"]
    assert caught.value.detail["count"] == 1
    assert host.calls == []


def test_a_plan_without_a_value_claim_still_lands() -> None:
    # A pre-055 plan states the design value but claims no write: value_key is
    # empty and value_visible keeps its default True, so nothing is dropped and
    # the plan must not be refused.
    host = FakeHost(pins=matching_pins())
    report = applier(host).execute_plan(make_plan())
    assert report["outcome"] == "ok", report["stopped"]
    assert host.calls[0] == m.ACTION_PLACE_COMPONENT
    placed = host.params[0]
    assert "valueKey" not in placed and "valueVisible" not in placed
    assert placed["designator"] == "U1"


def test_non_draw_plan_kind_is_refused() -> None:
    host = FakeHost()
    plan = ChangePlan(change=PlanChange(kind="component-value", before="1", after="2"))
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "UNSUPPORTED_PLAN_KIND"
    assert host.calls == []


# ---------------------------------------------------------------------------
# 4. transport honesty
# ---------------------------------------------------------------------------

def test_write_timeout_is_unknown_and_never_retried() -> None:
    host = FakeHost(raise_on=m.ACTION_PLACE_COMPONENT)
    applier_ = applier(host)
    receipt = applier_.call(
        m.ACTION_PLACE_COMPONENT, MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT],
    )
    assert host.calls == [m.ACTION_PLACE_COMPONENT]
    assert receipt["outcome"] == "unknown"
    assert receipt["wrote"] is None            # never "nothing was written"
    assert receipt["error"]["code"] == "REQUEST_TIMEOUT"
    assert receipt["retry"] == "not-attempted"
    assert applier_.receipts[-1] is receipt


def test_plan_stops_on_a_wire_timeout_without_drawing_the_rest() -> None:
    host = FakeHost(pins=matching_pins(), raise_on=m.ACTION_PLACE_WIRE)
    report = applier(host).execute_plan(make_plan())
    assert report["outcome"] == "stopped"
    assert report["stopped"]["stage"] == "wires"
    assert host.calls.count(m.ACTION_PLACE_WIRE) == 1
    assert m.ACTION_PLACE_POWER not in host.calls
    wire_receipt = [r for r in report["receipts"] if r["action"] == m.ACTION_PLACE_WIRE][0]
    assert wire_receipt["wrote"] is None


@pytest.mark.parametrize("mode", ["not-json", "ok-false"])
def test_a_non_answer_is_never_a_success(mode: str) -> None:
    host = FakeHost(mode=mode)
    receipt = applier(host).call(
        m.ACTION_PLACE_COMPONENT, MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT],
    )
    assert receipt["outcome"] == "error"
    assert receipt["error"]["code"] in ("INVALID_ENVELOPE", "HOST_REFUSED")
    assert receipt["payload"] is None
    assert host.created == []


def test_receipts_carry_invocation_transport_and_source_hash() -> None:
    host = FakeHost(pins=matching_pins())
    applier_ = applier(host)
    receipt = applier_.call(m.ACTION_PLACE_WIRE, MINIMAL_PARAMS[m.ACTION_PLACE_WIRE])
    assert receipt["invocation"]["attempted"] is True
    assert receipt["invocation"]["sourceSha256"]
    assert receipt["invocation"]["argv"][1:3] == ["invoke", "--session"]
    assert receipt["transport"]["returncode"] == 0
    assert receipt["transport"]["stdout"].startswith("{")
    assert receipt["expected"] == {"projectUuid": PROJECT, "pageUuid": PAGE}
    assert receipt["risk"] == "write"


def test_bad_identity_configuration_is_refused_at_construction() -> None:
    with pytest.raises(m.LcedaApplyError):
        m.LcedaApplier("exe", "session", expected_project_uuid="", expected_page_uuid=PAGE)
    with pytest.raises(m.LcedaApplyError):
        m.LcedaApplier("exe", " session", expected_project_uuid=PROJECT, expected_page_uuid=PAGE)


# ---------------------------------------------------------------------------
# 5. read-only actions stay read-only (used by the later acceptance)
# ---------------------------------------------------------------------------

def test_read_actions_do_not_claim_a_write() -> None:
    host = FakeHost(pins=matching_pins())
    for action, params in (
        (m.ACTION_COMPONENT_PINS, MINIMAL_PARAMS[m.ACTION_COMPONENT_PINS]),
        (m.ACTION_READBACK, MINIMAL_PARAMS[m.ACTION_READBACK]),
        (m.ACTION_GEOMETRY, {}),
        (m.ACTION_DOC_LIST, {}),
    ):
        receipt = applier(host).call(action, params)
        assert receipt["outcome"] == "ok", (action, receipt["error"])
        assert receipt["wrote"] is False
        assert receipt["risk"] == "read"


def test_device_pair_source_never_leaves_the_lcsc_placeholder_unexpanded() -> None:
    source = m.build_source(
        m.ACTION_PLACE_COMPONENT,
        {"deviceUuid": "dev", "libraryUuid": "lib", "x": 0, "y": 0},
        expected_project_uuid=PROJECT,
        expected_page_uuid=PAGE,
    )
    assert "@LCSC@" not in source
    assert "getByLcscIds([])" in source


# ---------------------------------------------------------------------------
# 6. fix066-s3: the plan's baseline, finite plan numbers, a dying runner, labels
# ---------------------------------------------------------------------------

def _with_baseline(**baseline: Any) -> ChangePlan:
    plan = make_plan()
    plan.change.draw_baseline = PlanDrawBaseline(page_uuid=PAGE, **baseline)
    return plan


def census_geometry() -> dict[str, Any]:
    """The flat ``sch.geometry`` dump shape the census reader consumes."""
    sections = {
        "components": [], "wires": [], "pins": [], "netlabels": [],
        "texts": [], "buses": [], "circles": [], "rectangles": [], "arcs": [],
        "polygons": [],
    }
    return {**sections, "meta": {"available": {key: True for key in sections}}}


def test_a_declared_baseline_is_read_before_the_first_write() -> None:
    # S3-H1: the recorded baseline was never compared, so a stale plan landed.
    # The geometry read comes first, and an answer this transport cannot turn into
    # a census is refused — no part, no wire, no flag is written.
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(_with_baseline(digest="a" * 64))
    assert caught.value.code == "UNVERIFIED_BASELINE"
    assert host.calls == [m.ACTION_GEOMETRY]
    assert host.created == []


def test_a_recorded_digest_that_does_not_match_the_page_is_refused() -> None:
    # The comparison is drawapply.guard_problems, reused: the page's census is
    # read and its digest is compared with the plan's, not blanket-refused.
    host = FakeHost(pins=matching_pins(), geometry=census_geometry())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(_with_baseline(digest="a" * 64))
    assert caught.value.code == "UNVERIFIED_BASELINE"
    assert caught.value.detail["problems"]
    assert "recorded" in " ".join(caught.value.detail["problems"])
    assert host.calls == [m.ACTION_GEOMETRY]
    assert host.created == []


def test_a_baseline_that_matches_the_page_lets_the_plan_land() -> None:
    from boardwise.engines import drawapply

    geometry = census_geometry()
    census = drawapply.canvas_census(geometry)
    host = FakeHost(pins=matching_pins(), geometry=geometry)
    report = applier(host).execute_plan(_with_baseline(
        components=census.components, wire_count=census.wire_count,
        netflag_count=census.netflag_count, netlabel_count=census.netlabel_count,
        unnumbered_count=census.unnumbered_count, pin_count=census.pin_count,
        digest=census.digest,
    ))
    assert report["outcome"] == "ok", report["stopped"]
    assert host.calls[0] == m.ACTION_GEOMETRY
    assert m.ACTION_PLACE_COMPONENT in host.calls


def test_a_census_without_a_digest_cannot_prove_the_page() -> None:
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(_with_baseline(components=["U9"]))
    assert caught.value.code == "UNVERIFIED_BASELINE"
    assert host.calls == [m.ACTION_GEOMETRY]
    assert host.created == []


@pytest.mark.parametrize("bad", ["left", float("nan"), float("inf")])
def test_a_bad_plan_coordinate_refuses_before_any_write(bad: Any) -> None:
    # S3-H2/H3: every planned number is checked before the first action, so a
    # second part nobody can place writes nothing at all.
    plan = make_plan()
    plan.change.draw_parts.append(PlanDrawPart(
        spec_id="U2", designator="U2", lcsc="C2287", x=bad, y=100.0,
        pins=[PlanDrawPin(number="1", dx=0.0, dy=0.0)],
    ))
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "INVALID_PLAN"
    assert host.calls == []
    assert host.created == []


def test_a_bad_wire_point_refuses_before_any_write() -> None:
    plan = make_plan()
    plan.change.draw_wires[0].points = [(100.0, 100.0), (float("nan"), 100.0)]
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "INVALID_PLAN"
    assert host.calls == []


def test_a_json_plan_carrying_nan_loads_but_is_invalid_plan(tmp_path: Path) -> None:
    # S3-H3: shared ChangePlan.load accepts NaN, so the JSON document reaches this
    # transport; it must refuse as INVALID_PLAN with zero writes instead of dying
    # inside _canonical with a bare ValueError.
    plan = make_plan()
    plan.change.draw_parts.append(PlanDrawPart(
        spec_id="U2", designator="U2", prefix="U", lcsc="C2287", value="LM2596",
        symbol_ref="regulator", symbol_hash="d" * 64,
        x=float("nan"), y=100.0, pins=[PlanDrawPin(number="1", dx=0.0, dy=0.0)],
    ))
    for part in plan.change.draw_parts:
        part.symbol_hash = "d" * 64
    plan.change.draw_flags[0].y = 100.0   # the flag sits on U1.2, as load demands
    document = plan.to_jsonable()
    document["source"].update({
        "inputSha256": "a" * 64, "layoutSha256": "b" * 64,
        "pageUuid": PAGE, "projectUuid": PROJECT,
    })
    for key in ("layoutSha256", "circuitSha256", "presentationSha256"):
        document["change"][key] = "c" * 64
    document["change"]["profiles"] = [{"symbolRef": "regulator", "geometryHash": "d" * 64}]
    path = tmp_path / "nan-plan.json"
    path.write_text(json.dumps(document, allow_nan=True), encoding="utf-8")
    loaded = ChangePlan.load(path)
    nan_part = next(part for part in loaded.change.draw_parts if part.designator == "U2")
    assert not math.isfinite(nan_part.x)
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(loaded)
    assert caught.value.code == "INVALID_PLAN"
    assert host.calls == []


def test_a_plan_number_canonical_json_cannot_encode_is_invalid_plan() -> None:
    # S3-H3: a number no finite leg names (``candidate``) still must not escape as
    # a bare ValueError from the digest step.
    plan = make_plan()
    plan.change.candidate = float("nan")  # type: ignore[assignment]
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "INVALID_PLAN"
    assert "canonical JSON" in caught.value.message
    assert host.calls == []


def test_two_parts_sharing_a_spec_id_are_refused_before_any_write() -> None:
    # S3-H4: ``placed`` is keyed by spec_id, so the second part overwrote the first
    # and the first primitive was never read back while the report said ok.
    plan = make_plan()
    plan.change.draw_parts.append(PlanDrawPart(
        spec_id="U1", designator="U2", lcsc="C2287", x=200.0, y=100.0,
        pins=[PlanDrawPin(number="1", dx=0.0, dy=0.0)],
    ))
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan)
    assert caught.value.code == "INVALID_PLAN"
    assert "spec_id" in caught.value.message
    assert host.calls == []


class _RunnerDies(FakeHost):
    """A runner that raises a bare exception on one action (after the spawn)."""

    def __init__(self, action: str, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.action = action

    def __call__(self, argv: list[str], timeout: float) -> Any:
        action = _action_of(argv[argv.index("--code") + 1])
        if action == self.action:
            self.calls.append(action)
            raise RuntimeError("injected runner died after spawn")
        return super().__call__(argv, timeout)


def test_a_runner_that_dies_on_a_write_is_unknown_not_unwritten() -> None:
    # S3-H5: the process may have written before it died; "the runner threw" is not
    # evidence that nothing was written.
    host = _RunnerDies(m.ACTION_PLACE_COMPONENT)
    receipt = applier(host).call(
        m.ACTION_PLACE_COMPONENT, MINIMAL_PARAMS[m.ACTION_PLACE_COMPONENT],
    )
    assert receipt["outcome"] == "unknown"
    assert receipt["wrote"] is None
    assert receipt["error"]["code"] == "RUNNER_ERROR"
    assert receipt["retry"] == "not-attempted"


def test_a_runner_that_dies_on_a_read_is_an_error_not_unknown() -> None:
    host = _RunnerDies(m.ACTION_DOC_LIST)
    receipt = applier(host).call(m.ACTION_DOC_LIST, {})
    assert receipt["outcome"] == "error"
    assert receipt["wrote"] is False
    assert receipt["error"]["code"] == "RUNNER_ERROR"


def test_a_plan_stops_when_the_runner_dies_on_a_write() -> None:
    host = _RunnerDies(m.ACTION_PLACE_WIRE, pins=matching_pins())
    report = applier(host).execute_plan(make_plan())
    assert report["outcome"] == "stopped"
    assert report["stopped"]["stage"] == "wires"
    assert [r["wrote"] for r in report["receipts"]
            if r["action"] == m.ACTION_PLACE_WIRE] == [None]


def test_a_ground_net_is_never_a_net_label() -> None:
    # S3-H6: a ground rail is a flag; a GND label would be welded onto the ground
    # net under the same name.
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(
            make_plan(), labels=[{"net": "GND", "x": 1.0, "y": 2.0}],
        )
    assert caught.value.code == "INVALID_PLAN"
    assert "ground" in caught.value.message.lower()
    assert host.calls == []


def test_a_net_label_on_a_net_the_plan_flags_is_refused() -> None:
    plan = make_plan()
    plan.change.draw_flags[0].net = "VBUS"
    plan.change.draw_flags[0].kind = "Power"
    host = FakeHost(pins=matching_pins())
    with pytest.raises(m.LcedaPlanError) as caught:
        applier(host).execute_plan(plan, labels=[{"net": "VBUS", "x": 1.0, "y": 2.0}])
    assert caught.value.code == "INVALID_PLAN"
    assert "flag" in caught.value.message
    assert host.calls == []


def test_a_signal_label_still_lands() -> None:
    host = FakeHost(pins=matching_pins())
    report = applier(host).execute_plan(
        make_plan(), labels=[{"net": "VIN", "x": 1.0, "y": 2.0}],
    )
    assert report["outcome"] == "ok", report["stopped"]
    assert m.ACTION_PLACE_NETLABEL in host.calls
