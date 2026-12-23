"""R3: placement-level pin->net side view (``boardwise.placementPinView/1``).

Facts-only contract tests through production parsers and the production
``checkup`` CLI path. All fixtures are synthetic records written under pytest
``tmp_path`` (plus tracked public fixtures read-only); no real project is
committed and no ``evidence/`` path is touched.
"""

from __future__ import annotations

import copy
import json
import zipfile
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.model import (
    TRUNCATED_BY_BLOCK_PORT,
    TRUNCATED_BY_CROSS_PAGE_DESIGNATOR,
    TRUNCATED_BY_DESIGNATOR,
    BoardModel,
    DesignModel,
)
from boardwise.engines import checkup
from boardwise.engines.review import (
    BUILTIN_RULES,
    placement_pin_view_summary,
    render_placement_pin_view_markdown,
    run_review,
)
from boardwise.parsers.enet import parse_enet
from boardwise.parsers.schematic import (
    build_project_model,
    build_schematic_model,
)
from tools.contract_validate import validate

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCHEMA = json.loads(
    (ROOT / "contracts" / "json" / "review-report-v1.schema.json").read_text(
        encoding="utf-8"
    )
)
DCDC = FIXTURES / "DCDC-12V9V转5V3V3_2026-09-27.epro2"

BOM = "Add into BOM"
CONVERT = "Convert to PCB"
INST_KEYS = {
    "instanceKey", "designator", "pageUuid", "inNetPins",
    "pins", "addIntoBom", "convertToPcb",
}
PIN_KEYS = {"number", "name", "net"}
SUMMARY_KEYS = {
    "version", "contract", "note", "designatorCount", "placementCount",
    "droppedPlacementCount", "totalPinCount", "droppedPinCount", "designators",
}
ENTRY_KEYS = {
    "designator", "placementCount", "droppedPlacementCount",
    "totalPinCount", "droppedPinCount", "byNet",
}
BYNET_KEYS = {"net", "keptPins", "droppedPins"}
REF_KEYS = {"instanceKey", "number", "name", "pageUuid", "boardUuid"}
NOTE_TEXT = (
    "并列事实披露：`net.pins` 仍只含首放置，相关网仍按截断判 UNKNOWN；"
    "此处列出各放置副本自身的引脚-网络归属供人工核对"
)


# --------------------------------------------------------------------------
# synthetic .epru / .epro2 record builders
# --------------------------------------------------------------------------


def _rec(type_: str, body: dict | None = None, id_: str | None = None) -> str:
    env: dict = {"type": type_, "ticket": 1}
    if id_ is not None:
        env["id"] = id_
    payload = json.dumps(body, separators=(",", ":")) if body is not None else ""
    return json.dumps(env, separators=(",", ":")) + "||" + payload + "|"


def _attr(uid: str, parent: str, key: str, value) -> str:
    return _rec("ATTR", {"parentId": parent, "key": key, "value": value}, id_=uid)


def _symbol_doc(
    uuid: str,
    pins: list[tuple],
    *,
    part_id: str = "R0402.1",
    title: str = "R0402",
    doc_type: int = 2,
    source: str | None = None,
) -> list[str]:
    """``pins`` rows are ``(number, dx, dy[, pin_part_id, zindex])`` in canvas local."""
    out = [_rec("DOCHEAD", {"docType": "SYMBOL", "uuid": uuid})]
    seen_parts: list[str] = []
    norm: list[tuple[str, float, float, str | None, int]] = []
    for index, row in enumerate(pins, start=1):
        number, dx, dy = row[0], row[1], row[2]
        p_part = row[3] if len(row) > 3 else (part_id if part_id else None)
        zindex = row[4] if len(row) > 4 else index
        norm.append((number, dx, dy, p_part, zindex))
        if p_part and p_part not in seen_parts:
            seen_parts.append(p_part)
    if not seen_parts and part_id:
        seen_parts = [part_id]
    for pid in seen_parts:
        out.append(_rec("PART", {"title": ""}, id_=pid))
    for number, dx, dy, p_part, zindex in norm:
        pid = f"{uuid}-pin{number}-{zindex}"
        body: dict = {"x": dx, "y": -dy, "zIndex": zindex}
        if p_part is not None:
            body["partId"] = p_part
        out.append(_rec("PIN", body, id_=pid))
        out.append(_attr(f"{pid}-num", pid, "Pin Number", number))
        out.append(_attr(f"{pid}-name", pid, "Pin Name", f"P{number}"))
        out.append(_attr(f"{pid}-type", pid, "Pin Type", "Passive"))
    meta: dict = {"title": title, "docType": doc_type}
    if source is not None:
        meta["source"] = source
    out.append(_rec("META", meta, id_=f"{uuid}-meta"))
    return out


def _device_doc(uuid: str, *, symbol: str, designator: str = "R?", extra=None) -> list[str]:
    attrs = {"Designator": designator, "Symbol": symbol}
    attrs.update(extra or {})
    return [
        _rec("DOCHEAD", {"docType": "DEVICE", "uuid": uuid}),
        _rec("META", {"title": uuid, "attributes": attrs}, id_=f"{uuid}-meta"),
    ]


def _board_doc(uuid: str, title: str, zindex: int) -> list[str]:
    return [
        _rec("DOCHEAD", {"docType": "BOARD", "uuid": uuid}),
        _rec("META", {"title": title, "zIndex": zindex}, id_=f"{uuid}-meta"),
    ]


def _sch_doc(uuid: str, board: str) -> list[str]:
    return [
        _rec("DOCHEAD", {"docType": "SCH", "uuid": uuid}),
        _rec("META", {"title": uuid, "board": board}, id_=f"{uuid}-meta"),
    ]


def _page_head(uuid: str, *, schematic: str | None = None) -> list[str]:
    out = [
        _rec("DOCHEAD", {"docType": "SCH_PAGE", "uuid": uuid}),
        _rec("CANVAS", {"originX": 0, "originY": 0, "unit": "0.01inch"}, id_=f"{uuid}-cv"),
    ]
    if schematic is not None:
        out.append(_rec("META", {"schematic": schematic}, id_=f"{uuid}-meta"))
    return out


def _place(
    uid: str,
    *,
    designator: str,
    symbol: str = "sym-r2",
    part_id: str = "R0402.1",
    x: float,
    y: float,
    device: str | None = None,
    unique_id: str | None = None,
    extra: list[tuple[str, str]] | None = None,
    with_record_id: bool = True,
    container: str | None = None,
) -> list[str]:
    parent = container or uid
    out = [_rec(
        "COMPONENT",
        {
            "partId": part_id, "x": x, "y": -y,
            "rotation": 0, "isMirror": False, "zIndex": 1,
        },
        id_=uid if with_record_id else None,
    )]
    out.append(_attr(f"{uid}-sym", parent, "Symbol", symbol))
    out.append(_attr(f"{uid}-des", parent, "Designator", designator))
    if device is not None:
        out.append(_attr(f"{uid}-dev", parent, "Device", device))
    if unique_id is not None:
        out.append(_attr(f"{uid}-uid", parent, "Unique ID", unique_id))
    for idx, (key, value) in enumerate(extra or ()):
        out.append(_attr(f"{uid}-ex{idx}", parent, key, value))
    return out


def _wire(gid: str, x0: float, y0: float, x1: float, y1: float, net: str) -> list[str]:
    return [
        _rec("WIRE", {"zIndex": 40}, id_=gid),
        _rec(
            "LINE",
            {
                "lineGroup": gid,
                "startX": x0, "startY": -y0,
                "endX": x1, "endY": -y1,
            },
            id_=f"{gid}-l0",
        ),
        _attr(f"{gid}-net", gid, "NET", net),
    ]


def _no_connect(uid: str, container: str, zindex: int) -> str:
    return _attr(f"{uid}-nc{zindex}", f"{container}-e{zindex}", "NO_CONNECT", "yes")


def _write_epro2(tmp_path: Path, name: str, lines: list[str]) -> Path:
    path = tmp_path / name
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("synth.epru", "\n".join(lines) + "\n")
        archive.writestr("project2.json", json.dumps({"title": "SYNTH_BOARD"}))
    return path


def _pin_map(inst: dict) -> dict[str, str | None]:
    return {p["number"]: p["net"] for p in inst["pins"]}


def _multi_net_members(model: DesignModel) -> dict[tuple[str, str], list[str]]:
    where: dict[tuple[str, str], list[str]] = {}
    for name, net in model.nets.items():
        for d, p in net.pins:
            where.setdefault((d, p), []).append(name)
    return {k: v for k, v in where.items() if len(v) > 1}


def _isolated_2pin_part(
    uid: str,
    designator: str,
    x: float,
    y: float,
    net1: str,
    net2: str | None,
    *,
    unique_id: str | None = None,
    extra: list[tuple[str, str]] | None = None,
    with_record_id: bool = True,
    container: str | None = None,
    prefix: str | None = None,
) -> list[str]:
    """One 2-pin placement with pin1 on ``net1`` wire and pin2 on ``net2`` or NC."""
    tag = prefix or uid
    out = _place(
        uid, designator=designator, x=x, y=y, unique_id=unique_id,
        extra=extra, with_record_id=with_record_id, container=container,
    )
    out += _wire(f"{tag}-w1", x, y, x - 40.0, y, net1)
    if net2 is not None:
        out += _wire(f"{tag}-w2", x + 20.0, y, x + 60.0, y, net2)
    else:
        out.append(_no_connect(f"{tag}", container or uid, 2))
    return out


def _base_docs() -> list[str]:
    return _symbol_doc(
        "sym-r2", [("1", 0.0, 0.0), ("2", 20.0, 0.0)], part_id="R0402.1"
    ) + _device_doc("dev-r2", symbol="sym-r2")


def _three_copy_board(tmp_path: Path, name: str = "three.epro2") -> Path:
    """R1 x3 (copy2 pin2 NC), R9 x2 (no Unique ID), R2 single, U1 552 two units."""
    lines = _base_docs()
    # 552 dual-unit symbol: unit .1 pins 1,2 at dy 0/20; unit .2 pins 3,4 at dy 40/60.
    lines += _symbol_doc(
        "sym-u2",
        [
            ("1", 0.0, 0.0, "U2X.1", 1), ("2", 20.0, 0.0, "U2X.1", 2),
            ("3", 0.0, 40.0, "U2X.2", 3), ("4", 20.0, 40.0, "U2X.2", 4),
        ],
        title="U2DUAL",
    )
    lines += _device_doc("dev-u2", symbol="sym-u2", designator="U?")
    return _write_epro2(tmp_path, name, _three_copy_lines(lines))


def _three_copy_lines(lines: list[str]) -> list[str]:
    lines = list(lines)
    lines += _page_head("p1")
    # R1: 3 copies on distinct nets, copy1 mixed assembly flags (kept in product_only),
    # copy2 no BOM/PCB flags (absent -> None) and pin2 NC.
    lines += _isolated_2pin_part(
        "r1a", "R1", 100.0, 100.0, "NET_K1", "NET_K2",
        unique_id="u-r1-0", extra=[(BOM, "yes"), (CONVERT, "yes")],
    )
    lines += _isolated_2pin_part(
        "r1b", "R1", 300.0, 100.0, "NET_D1", "NET_D2",
        unique_id="u-r1-1", extra=[(BOM, "no"), (CONVERT, "yes")],
    )
    lines += _isolated_2pin_part(
        "r1c", "R1", 500.0, 100.0, "NET_D3", None,
        unique_id="u-r1-2",
    )
    # R9: two copies with no Unique ID anywhere -> fallback to record_id.
    lines += _isolated_2pin_part("r9-first", "R9", 700.0, 100.0, "NET_R9_A", "NET_R9_B")
    lines += _isolated_2pin_part("r9-second", "R9", 900.0, 100.0, "NET_R9_C", "NET_R9_D")
    # Single placement R2 (must never enter the view).
    lines += _isolated_2pin_part("r2-single", "R2", 1100.0, 100.0, "NET_SINGLE", "NET_SINGLE_2")
    # 552 two units of one physical part U1 (same Unique ID + Device, distinct partId).
    # Pin 1/3 stubs go left, pin 2/4 stubs go right on separate y rows: zero overlap.
    lines += _place(
        "u1-unit1", designator="U1", symbol="sym-u2", part_id="U2X.1",
        x=1400.0, y=100.0, device="dev-u2", unique_id="u-u1-shared",
    )
    lines += _wire("u1-w1", 1400.0, 100.0, 1360.0, 100.0, "U1_N1")
    lines += _wire("u1-w2", 1420.0, 100.0, 1460.0, 100.0, "U1_N2")
    lines += _place(
        "u1-unit2", designator="U1", symbol="sym-u2", part_id="U2X.2",
        x=1400.0, y=100.0, device="dev-u2", unique_id="u-u1-shared",
    )
    lines += _wire("u1-w3", 1400.0, 140.0, 1360.0, 140.0, "U1_N3")
    lines += _wire("u1-w4", 1420.0, 140.0, 1460.0, 140.0, "U1_N4")
    return lines


# --------------------------------------------------------------------------
# I1: net.pins unchanged while dropped copies' own pin->net stays visible
# --------------------------------------------------------------------------


def test_i1_net_pins_unpolluted_and_dropped_pin_net_orthogonally_visible(tmp_path):
    path = _three_copy_board(tmp_path)
    model = build_schematic_model(path)

    assert model.duplicate_designators == ["R1", "R9"]
    assert model.cross_page_designators == {}
    assert list(model.placement_pin_view) == ["R1", "R9"]
    assert set(model.placement_pin_view) == (
        set(model.duplicate_designators) | set(model.cross_page_designators)
    )

    # Kept members still sit on their own nets; dropped copies claim no member.
    assert ("R1", "1") in model.nets["NET_K1"].pins
    assert ("R1", "2") in model.nets["NET_K2"].pins
    for absent_net in ("NET_D1", "NET_D3"):
        assert ("R1", "1") not in model.nets[absent_net].pins
    assert ("R1", "2") not in model.nets["NET_D2"].pins
    assert model.nets["NET_D3"].pins == []  # 105: net created, member dropped
    assert ("R9", "1") in model.nets["NET_R9_A"].pins
    assert ("R9", "1") not in model.nets["NET_R9_C"].pins
    assert ("R9", "2") not in model.nets["NET_R9_D"].pins
    assert _multi_net_members(model) == {}  # no (designator, pin) on two nets

    v1 = model.placement_pin_view["R1"]
    assert len(v1) == 3
    assert [i["instanceKey"] for i in v1] == ["u-r1-0", "u-r1-1", "u-r1-2"]
    assert [i["inNetPins"] for i in v1] == [True, False, False]
    assert [i["pageUuid"] for i in v1] == ["p1", "p1", "p1"]
    assert [_pin_map(i) for i in v1] == [
        {"1": "NET_K1", "2": "NET_K2"},
        {"1": "NET_D1", "2": "NET_D2"},
        {"1": "NET_D3", "2": None},
    ]
    # Orthogonal fact: the dropped copy pin1 reads NET_D3 which has zero net.pins
    # members, and the view did not derive it from model.components / net.pins.
    assert _pin_map(v1[1]) != {p.number: p.net for p in model.components["R1"].pins}
    assert _pin_map(v1[0]) == {p.number: p.net for p in model.components["R1"].pins}

    v9 = model.placement_pin_view["R9"]
    assert [i["instanceKey"] for i in v9] == ["r9-first", "r9-second"]
    assert [i["inNetPins"] for i in v9] == [True, False]
    assert _pin_map(v9[1]) == {"1": "NET_R9_C", "2": "NET_R9_D"}

    for items in model.placement_pin_view.values():
        for inst in items:
            assert set(inst) == INST_KEYS
            assert isinstance(inst["designator"], str) and inst["designator"]
            assert isinstance(inst["inNetPins"], bool)
            for p in inst["pins"]:
                assert set(p) == PIN_KEYS
                assert isinstance(p["number"], str) and isinstance(p["name"], str)
                assert p["net"] is None or isinstance(p["net"], str)
                member = (inst["designator"], p["number"])
                if inst["inNetPins"] and p["net"] is not None:
                    assert member in model.nets[p["net"]].pins
                if not inst["inNetPins"] and p["net"] in ("NET_D1", "NET_D2", "NET_D3", "NET_R9_C", "NET_R9_D"):
                    assert member not in model.nets[p["net"]].pins


def test_i1b_same_net_dropped_copy_never_duplicates_net_pins_member(tmp_path):
    lines = _base_docs() + _page_head("p1")
    lines += _isolated_2pin_part("s1", "R1", 100.0, 100.0, "SHARED_NET", "K2_NET")
    lines += _isolated_2pin_part("s2", "R1", 300.0, 100.0, "SHARED_NET", "D_ONLY_NET")
    model = build_schematic_model(_write_epro2(tmp_path, "same_net.epro2", lines))

    # Kept wrote ("R1", "1") once; the dropped copy on the same net did not write it again.
    assert model.nets["SHARED_NET"].pins.count(("R1", "1")) == 1
    assert model.nets["D_ONLY_NET"].pins == []
    v = model.placement_pin_view["R1"]
    assert [i["inNetPins"] for i in v] == [True, False]
    assert [_pin_map(i)["1"] for i in v] == ["SHARED_NET", "SHARED_NET"]

    summary = placement_pin_view_summary(model)
    (entry,) = summary["designators"]
    row = next(r for r in entry["byNet"] if r["net"] == "SHARED_NET")
    assert len(row["keptPins"]) == 1 and len(row["droppedPins"]) == 1
    assert row["keptPins"][0]["instanceKey"] != row["droppedPins"][0]["instanceKey"]


# --------------------------------------------------------------------------
# I2: unproven / run_review / report verdict / exit code unchanged
# --------------------------------------------------------------------------


def test_i2_unproven_and_run_review_identical_with_or_without_view(tmp_path):
    path = _three_copy_board(tmp_path)
    rules_before = list(BUILTIN_RULES)
    project = build_project_model(path)
    board = build_schematic_model(path)

    for target in (project, board):
        boards = target.boards if hasattr(target, "boards") else [target]
        unproven_before = [copy.deepcopy(b.unproven_nets) for b in boards]
        reasons_before = [copy.deepcopy(b.unproven_reasons) for b in boards]
        pins_before = [{n: list(net.pins) for n, net in b.nets.items()} for b in boards]
        flags_before = [copy.deepcopy(b.duplicate_placement_flags) for b in boards]

        findings_with = run_review(target)
        cleared = copy.deepcopy(target)
        for b in (cleared.boards if hasattr(cleared, "boards") else [cleared]):
            b.placement_pin_view = {}
        findings_without = run_review(cleared)

        assert [asdict(f) for f in findings_with] == [asdict(f) for f in findings_without]
        assert Counter(
            (f.rule_id, f.severity, str(f.target), f.message) for f in findings_with
        ) == Counter(
            (f.rule_id, f.severity, str(f.target), f.message) for f in findings_without
        )
        assert [b.unproven_nets for b in boards] == unproven_before
        assert [b.unproven_reasons for b in boards] == reasons_before
        assert [{n: list(net.pins) for n, net in b.nets.items()} for b in boards] == pins_before
        assert [b.duplicate_placement_flags for b in boards] == flags_before

    assert "NET_D1" in board.unproven_nets and "NET_D3" in board.unproven_nets
    assert board.unproven_reason("NET_D1")[0] == TRUNCATED_BY_DESIGNATOR
    assert any(f.rule_id == "conn-duplicate-designators" for f in run_review(board))
    assert list(BUILTIN_RULES) == rules_before and len(BUILTIN_RULES) == len(rules_before)


def _without_envelope(report: dict) -> dict:
    out = copy.deepcopy(report)
    out.pop("generatedAt", None)
    out["board_report"] = {
        k: v for k, v in out["board_report"].items() if k != "placementPinView"
    }
    if isinstance(out.get("ai_slots"), dict) and "warning_triage_note" in out["ai_slots"]:
        out["ai_slots"]["warning_triage_note"] = "<warning_triage_note>"
    return out


def test_i2_cli_report_verdict_markdown_and_schema_stay_consistent(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_NO_AUTO_DAEMON", "1")
    path = _three_copy_board(tmp_path)
    out_with = tmp_path / "with_view"
    out_base = tmp_path / "no_view"

    code_with = cli.main(["checkup", "--file", str(path), "--out", str(out_with)])
    with monkeypatch.context() as mp:
        mp.setattr(cli, "placement_pin_view_summary", lambda _model: None)
        code_base = cli.main(["checkup", "--file", str(path), "--out", str(out_base)])

    rep_with = json.loads((out_with / "report.json").read_text(encoding="utf-8"))
    rep_base = json.loads((out_base / "report.json").read_text(encoding="utf-8"))
    assert code_with == code_base
    assert "placementPinView" in rep_with["board_report"]
    assert "placementPinView" not in rep_base["board_report"]
    # The only ai_slots difference is the --out path quoted in warning_triage_note:
    assert str(out_with) in rep_with["ai_slots"]["warning_triage_note"]
    assert str(out_base) in rep_base["ai_slots"]["warning_triage_note"]
    assert {k: v for k, v in rep_with["ai_slots"].items() if k != "warning_triage_note"} == {
        k: v for k, v in rep_base["ai_slots"].items() if k != "warning_triage_note"
    }
    assert _without_envelope(rep_with) == _without_envelope(rep_base)
    for key in ("completion", "conclusion", "summary", "findings", "model", "source"):
        assert rep_with[key] == rep_base[key], key
    assert rep_with["completion"]["verdict"] == rep_base["completion"]["verdict"]

    bmd_with = (out_with / "board-report.md").read_text(encoding="utf-8")
    bmd_base = (out_base / "board-report.md").read_text(encoding="utf-8")
    rmd_with = (out_with / "report.md").read_text(encoding="utf-8")
    rmd_base = (out_base / "report.md").read_text(encoding="utf-8")
    assert bmd_base == checkup.render_board_report(rep_base)
    assert rmd_base == checkup.render_report_markdown(rep_base)
    # Compare against the same-run payload with only the new key removed so the
    # embedded generatedAt timestamp can never straddle a one-second tick.
    rep_with_no_ppv = copy.deepcopy(rep_with)
    rep_with_no_ppv["board_report"].pop("placementPinView", None)
    expected_bmd = checkup.render_board_report(rep_with_no_ppv)
    expected_rmd = checkup.render_report_markdown(rep_with_no_ppv)
    assert bmd_with.startswith(expected_bmd.rstrip("\n"))
    assert rmd_with.startswith(expected_rmd.rstrip("\n"))
    # And the two runs' Markdown still agree once the timestamp line is ignored.
    assert bmd_base == checkup.render_board_report(rep_base)
    for md in (bmd_with, rmd_with):
        assert "## 重复位号放置实例网络视图（并列事实披露）" in md
        assert NOTE_TEXT in md
        assert "NET_D1" in md and "NET_D3" in md and "NET_R9_C" in md
        assert "u-r1-1" in md and "u-r1-2" in md
    for md in (bmd_base, rmd_base):
        assert "重复位号放置实例网络视图" not in md and NOTE_TEXT not in md
    assert validate(rep_with, SCHEMA) == []


def test_i2_regate_preserves_persisted_placement_pin_view_by_deepcopy(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    path = _three_copy_board(tmp_path)
    out_dir = tmp_path / "out"
    assert cli.main(["checkup", "--file", str(path), "--out", str(out_dir)]) in (0, 1, 3)
    on_disk = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    original_ppv = copy.deepcopy(on_disk["board_report"]["placementPinView"])

    # Simulate a re-gate from disk (triage / need-datasheet / finalize writer):
    # no placement_pin_view argument is passed, yet the disclosure survives.
    re_out = tmp_path / "regated"
    cli._write_checkup_report(re_out, on_disk)
    re_saved = json.loads((re_out / "report.json").read_text(encoding="utf-8"))
    assert re_saved["board_report"]["placementPinView"] == original_ppv
    re_saved["board_report"]["placementPinView"]["designators"][0]["totalPinCount"] = -999
    assert on_disk["board_report"]["placementPinView"] == original_ppv

    # Explicitly passing an empty view omits the key rather than keeping stale data.
    cli._derive_checkup_report_sections(on_disk, placement_pin_view={})
    assert "placementPinView" not in on_disk["board_report"]


# --------------------------------------------------------------------------
# I3: no-duplicate model has zero trace in view, board_report and Markdown
# --------------------------------------------------------------------------


def test_i3_no_duplicate_model_omits_key_and_keeps_markdown_byte_identical(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    lines = _base_docs() + _page_head("p1")
    lines += _isolated_2pin_part("n1", "R1", 100.0, 100.0, "N1A", "N1B")
    lines += _isolated_2pin_part("n2", "R2", 300.0, 100.0, "N2A", "N2B")
    path = _write_epro2(tmp_path, "plain.epro2", lines)
    model = build_schematic_model(path)

    assert model.placement_pin_view == {}
    assert placement_pin_view_summary(model) is None
    assert placement_pin_view_summary({}) is None
    assert placement_pin_view_summary(None) is None
    assert placement_pin_view_summary(42) is None
    assert placement_pin_view_summary([]) is None
    assert DesignModel().placement_pin_view == {}
    assert BoardModel().placement_pin_view == {}
    fresh = BoardModel()
    fresh.placement_pin_view["R9"] = []
    assert DesignModel().placement_pin_view == {} and BoardModel().placement_pin_view == {}
    assert set(model.components) == {"R1", "R2"}
    assert render_placement_pin_view_markdown(None) == ""
    assert render_placement_pin_view_markdown({}) == ""
    assert render_placement_pin_view_markdown({"designators": []}) == ""

    out = tmp_path / "plain_out"
    code = cli.main(["checkup", "--file", str(path), "--out", str(out)])
    assert code in (0, 1, 3)
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert "placementPinView" not in report["board_report"]
    # Byte-for-byte equality with the untouched checkup renderers:
    assert (out / "board-report.md").read_text(encoding="utf-8") == checkup.render_board_report(report)
    assert (out / "report.md").read_text(encoding="utf-8") == checkup.render_report_markdown(report)
    assert validate(report, SCHEMA) == []
# --------------------------------------------------------------------------
# I4: coverage matrix (cross-page, multi-board, 552, uid keys, flags, NC)
# --------------------------------------------------------------------------


def _assert_summary_conservation(summary: dict) -> None:
    assert set(summary) == SUMMARY_KEYS
    assert summary["version"] == 1
    assert summary["contract"] == "boardwise.placementPinView/1"
    assert summary["note"] == NOTE_TEXT
    entries = summary["designators"]
    assert summary["designatorCount"] == len(entries)
    assert [e["designator"] for e in entries] == sorted(e["designator"] for e in entries)
    assert summary["placementCount"] == sum(e["placementCount"] for e in entries)
    assert summary["droppedPlacementCount"] == sum(e["droppedPlacementCount"] for e in entries)
    assert summary["totalPinCount"] == sum(e["totalPinCount"] for e in entries)
    assert summary["droppedPinCount"] == sum(e["droppedPinCount"] for e in entries)
    for entry in entries:
        assert set(entry) == ENTRY_KEYS
        rows = entry["byNet"]
        nets_in_rows = [r["net"] for r in rows]
        str_nets = [n for n in nets_in_rows if n is not None]
        assert str_nets == sorted(str_nets)
        if None in nets_in_rows:
            assert nets_in_rows[-1] is None and nets_in_rows.count(None) == 1
        assert sum(len(r["keptPins"]) + len(r["droppedPins"]) for r in rows) == entry["totalPinCount"]
        assert sum(len(r["droppedPins"]) for r in rows) == entry["droppedPinCount"]
        for r in rows:
            assert set(r) == BYNET_KEYS
            for ref in r["keptPins"] + r["droppedPins"]:
                assert set(ref) == REF_KEYS
                assert isinstance(ref["number"], str) and ref["number"]
                assert isinstance(ref["pageUuid"], str)
                assert isinstance(ref["boardUuid"], str)


def test_i4_cross_page_and_mixed_repeats_in_board_domain(tmp_path):
    lines = _base_docs() + _page_head("p1")
    lines += _isolated_2pin_part("xp1a", "R1", 100.0, 100.0, "XP_A", "XP_B", unique_id="u-xp-0")
    lines += _isolated_2pin_part("r3a", "R3", 400.0, 100.0, "R3_A", "R3_B")
    lines += _isolated_2pin_part("r3b", "R3", 600.0, 100.0, "R3_C", "R3_D")
    lines += _page_head("p2")
    lines += _isolated_2pin_part("xp1b", "R1", 100.0, 300.0, "XP_C", "XP_D", unique_id="u-xp-1")
    lines += _isolated_2pin_part("r3c", "R3", 400.0, 300.0, "R3_E", "R3_F")
    path = _write_epro2(tmp_path, "cross_page.epro2", lines)
    model = build_schematic_model(path)

    assert model.duplicate_designators == ["R3"]
    assert model.cross_page_designators == {"R1": ["p1", "p2"]}
    assert set(model.placement_pin_view) == {"R1", "R3"}
    assert list(model.placement_pin_view) == ["R1", "R3"]

    r1_view = model.placement_pin_view["R1"]
    r1_flags = model.duplicate_placement_flags["R1"]
    assert len(r1_view) == 2
    assert [i["pageUuid"] for i in r1_view] == [f["page"] for f in r1_flags] == ["p1", "p2"]
    assert [i["inNetPins"] for i in r1_view] == [True, False]
    assert _pin_map(r1_view[1]) == {"1": "XP_C", "2": "XP_D"}
    assert ("R1", "1") not in model.nets["XP_C"].pins
    assert model.unproven_reason("XP_C")[0] == TRUNCATED_BY_CROSS_PAGE_DESIGNATOR

    r3_view = model.placement_pin_view["R3"]
    r3_flags = model.duplicate_placement_flags["R3"]
    assert len(r3_view) == 3
    assert [i["pageUuid"] for i in r3_view] == [f["page"] for f in r3_flags]
    assert sorted(i["pageUuid"] for i in r3_view) == ["p1", "p1", "p2"]
    assert [i["inNetPins"] for i in r3_view] == [True, False, False]
    assert [_pin_map(i)["1"] for i in r3_view] == ["R3_A", "R3_C", "R3_E"]

    summary = placement_pin_view_summary(model)
    _assert_summary_conservation(summary)


def test_i4_multi_board_models_keep_board_domains_and_cross_board_names_out(tmp_path):
    lines = _base_docs()
    lines += _board_doc("b1", "PCB1", 1) + _sch_doc("s1", "b1")
    lines += _board_doc("b2", "PCB2", 2) + _sch_doc("s2", "b2")
    lines += _page_head("pa", schematic="s1")
    lines += _isolated_2pin_part("b1r1a", "R1", 100.0, 100.0, "B1_A", "B1_B")
    lines += _isolated_2pin_part("b1r1b", "R1", 300.0, 100.0, "B1_C", "B1_D")
    lines += _isolated_2pin_part("b1x9", "X9", 500.0, 100.0, "X9_B1", "X9_B1_2")
    lines += _page_head("pb", schematic="s2")
    lines += _isolated_2pin_part("b2r1", "R1", 100.0, 300.0, "B2_R1A", "B2_R1B")
    lines += _isolated_2pin_part("b2r2a", "R2", 400.0, 300.0, "B2_R2A", "B2_R2B")
    lines += _isolated_2pin_part("b2r2b", "R2", 600.0, 300.0, "B2_R2C", "B2_R2D")
    lines += _isolated_2pin_part("b2x9", "X9", 800.0, 300.0, "X9_B2", "X9_B2_2")
    path = _write_epro2(tmp_path, "multi_board.epro2", lines)
    project = build_project_model(path)

    assert len(project.boards) == 2
    b1, b2 = project.boards
    assert (b1.board.uuid, b2.board.uuid) == ("b1", "b2")
    assert b1.duplicate_designators == ["R1"]
    assert b2.duplicate_designators == ["R2"]
    assert list(b1.placement_pin_view) == ["R1"]
    assert list(b2.placement_pin_view) == ["R2"]
    assert len(b1.placement_pin_view["R1"]) == 2
    assert {p["net"] for i in b1.placement_pin_view["R1"] for p in i["pins"]} == {
        "B1_A", "B1_B", "B1_C", "B1_D",
    }
    assert "X9" in b1.cross_board_designators and "X9" in b2.cross_board_designators
    assert "X9" not in b1.placement_pin_view and "X9" not in b2.placement_pin_view
    assert "R1" in b2.cross_board_designators and "R1" not in b2.placement_pin_view

    s_project = placement_pin_view_summary(project)
    _assert_summary_conservation(s_project)
    assert s_project["designatorCount"] == 2
    for entry in s_project["designators"]:
        for row in entry["byNet"]:
            for ref in row["keptPins"] + row["droppedPins"]:
                expected_b = "b1" if entry["designator"] == "R1" else "b2"
                assert ref["boardUuid"] == expected_b

    assert placement_pin_view_summary(b1) == placement_pin_view_summary(b1.placement_pin_view)
    assert all(
        ref["boardUuid"] == ""
        for e in placement_pin_view_summary(b1)["designators"]
        for r in e["byNet"] for ref in (r["keptPins"] + r["droppedPins"])
    )


def test_i4_552_multi_unit_is_excluded_and_never_truncated(tmp_path):
    model = build_schematic_model(_three_copy_board(tmp_path))
    assert "U1" in model.components
    assert "U1" not in model.duplicate_designators
    assert "U1" not in model.cross_page_designators
    assert "U1" not in model.placement_pin_view
    for number, net_name in (("1", "U1_N1"), ("2", "U1_N2"), ("3", "U1_N3"), ("4", "U1_N4")):
        assert ("U1", number) in model.nets[net_name].pins
        assert net_name not in model.unproven_nets
    assert "R2" not in model.placement_pin_view


def test_i4_instance_key_collision_chain_missing_uid_and_missing_record_id(tmp_path):
    lines = _base_docs() + _page_head("p1")
    lines += _isolated_2pin_part("k0", "R4", 100.0, 100.0, "N_K0", "N_K0_2", unique_id="K")
    lines += _isolated_2pin_part("k1", "R4", 300.0, 100.0, "N_K1", "N_K1_2", unique_id="K")
    lines += _isolated_2pin_part("k2", "R4", 500.0, 100.0, "N_K2", "N_K2_2", unique_id="K#2")
    lines += _isolated_2pin_part(
        "k3", "R4", 700.0, 100.0, "N_K3", "N_K3_2",
        unique_id=None, with_record_id=False, container="ct-k3",
    )
    lines += _isolated_2pin_part(
        "q0", "R5", 900.0, 100.0, "N_Q0", "N_Q0_2",
        with_record_id=False, container="ct-q0",
    )
    lines += _isolated_2pin_part(
        "q1", "R5", 1100.0, 100.0, "N_Q1", "N_Q1_2",
        with_record_id=False, container="ct-q1",
    )
    model = build_schematic_model(_write_epro2(tmp_path, "keys.epro2", lines))

    r4 = model.placement_pin_view["R4"]
    assert len(r4) == 4
    keys4 = [i["instanceKey"] for i in r4]
    assert keys4[:3] == ["K", "K#2", "K#2#2"]
    assert all(isinstance(k, str) and k for k in keys4)
    assert len(set(keys4)) == 4
    assert [_pin_map(i)["1"] for i in r4] == ["N_K0", "N_K1", "N_K2", "N_K3"]
    assert [i["inNetPins"] for i in r4] == [True, False, False, False]

    r5 = model.placement_pin_view["R5"]
    assert len(r5) == 2
    keys5 = [i["instanceKey"] for i in r5]
    assert all(k and k.startswith("placement@p1") for k in keys5)
    assert len(set(keys5)) == 2
    assert [_pin_map(i)["1"] for i in r5] == ["N_Q0", "N_Q1"]

    all_keys = [i["instanceKey"] for items in model.placement_pin_view.values() for i in items]
    assert len(all_keys) == len(set(all_keys))


def test_i4_assembly_tri_state_aligns_with_1223_flags_and_summary_counts(tmp_path):
    model = build_schematic_model(_three_copy_board(tmp_path))
    for designator, items in model.placement_pin_view.items():
        flags = model.duplicate_placement_flags[designator]
        assert [i["pageUuid"] for i in items] == [f["page"] for f in flags]
        assert [i["addIntoBom"] for i in items] == [f["add_into_bom"] for f in flags]
        assert [i["convertToPcb"] for i in items] == [f["convert_to_pcb"] for f in flags]

    r1 = model.placement_pin_view["R1"]
    assert [i["addIntoBom"] for i in r1] == ["yes", "no", None]
    assert [i["convertToPcb"] for i in r1] == ["yes", "yes", None]

    summary = placement_pin_view_summary(model)
    _assert_summary_conservation(summary)
    assert summary["designatorCount"] == 2
    assert summary["placementCount"] == 5
    assert summary["droppedPlacementCount"] == 3
    assert summary["totalPinCount"] == 10
    assert summary["droppedPinCount"] == 6
    e_r1 = summary["designators"][0]
    assert e_r1["designator"] == "R1" and e_r1["totalPinCount"] == 6 and e_r1["droppedPinCount"] == 4
    assert e_r1["byNet"][-1]["net"] is None
    assert len(e_r1["byNet"][-1]["droppedPins"]) == 1
    assert e_r1["byNet"][-1]["keptPins"] == []


def test_i4_summary_and_view_immutability_and_two_consumer_equivalence(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    path = _three_copy_board(tmp_path)
    board = build_schematic_model(path)
    snapshot = json.loads(json.dumps(board.placement_pin_view, sort_keys=True))

    s_model = placement_pin_view_summary(board)
    s_dict = placement_pin_view_summary(board.placement_pin_view)
    assert s_model == s_dict
    s_model["designators"][0]["byNet"][0]["keptPins"].clear()
    s_model["designators"].append({"designator": "BOGUS"})
    s_model["note"] = "mutated"
    s_dict["designators"][0]["totalPinCount"] = 0
    assert board.placement_pin_view == snapshot
    assert placement_pin_view_summary(board) == placement_pin_view_summary(snapshot)
    s_fresh = placement_pin_view_summary(board)
    non_empty_kept = next(
        row["keptPins"] for row in s_fresh["designators"][0]["byNet"] if row["keptPins"]
    )
    non_empty_kept[0]["number"] = "XXX"
    non_empty_kept.append({"instanceKey": "BOGUS"})
    assert board.placement_pin_view == snapshot

    out = tmp_path / "consumer_out"
    code = cli.main(["checkup", "--file", str(path), "--out", str(out)])
    assert code in (0, 1, 3)
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    loaded_model = cli._load_model(path, view="schematic", product_only=True)[0]
    assert report["board_report"]["placementPinView"] == placement_pin_view_summary(loaded_model)
    cli_rows = [
        (e["designator"], r["net"], [(p["instanceKey"], p["number"]) for p in r["droppedPins"]])
        for e in report["board_report"]["placementPinView"]["designators"] for r in e["byNet"]
    ]
    pure_rows = [
        (e["designator"], r["net"], [(p["instanceKey"], p["number"]) for p in r["droppedPins"]])
        for e in placement_pin_view_summary(board)["designators"] for r in e["byNet"]
    ]
    assert cli_rows == pure_rows

    proj_board = build_project_model(path).boards[0]
    assert proj_board.placement_pin_view == board.placement_pin_view


def test_i4_enet_and_per_page_merge_keep_empty_view_and_omit_report_key(tmp_path):
    enet_data = {
        "version": "1.0",
        "components": {
            "uid-a": {
                "props": {"Designator": "R1", "Value": "1k"},
                "pinInfoMap": {
                    "1": {"number": "1", "name": "1", "net": "EA"},
                    "2": {"number": "2", "name": "2", "net": "EB"},
                },
            },
            "uid-b": {
                "props": {"Designator": "R1", "Value": "2k"},
                "pinInfoMap": {
                    "1": {"number": "1", "name": "1", "net": "EC"},
                    "2": {"number": "2", "name": "2", "net": ""},
                },
            },
        },
    }
    enet_path = tmp_path / "synth.enet"
    enet_path.write_text(json.dumps(enet_data), encoding="utf-8")
    for product_only in (False, True):
        m = parse_enet(enet_path, product_only=product_only)
        assert m.placement_pin_view == {}
        assert placement_pin_view_summary(m) is None
    assert "R1" in m.duplicate_designators or "R1" in m.unproven_nets

    tracked_enet = parse_enet(FIXTURES / "board24v.enet")
    assert tracked_enet.placement_pin_view == {}

    lines1 = _base_docs() + _page_head("pg1") + _isolated_2pin_part("m1", "R1", 100.0, 100.0, "P1A", "P1B")
    lines2 = _base_docs() + _page_head("pg2") + _isolated_2pin_part("m2", "R1", 100.0, 100.0, "P2A", "P2B")
    m1 = build_schematic_model(_write_epro2(tmp_path, "pg1.epro2", lines1))
    m2 = build_schematic_model(_write_epro2(tmp_path, "pg2.epro2", lines2))
    notes: list[str] = []
    merged = cli._merge_schematic_models([m1, m2], notes=notes)
    merged_boards = merged.boards if hasattr(merged, "boards") else [merged]
    assert len(merged_boards) == 1
    merged_board = merged_boards[0]
    assert "R1" in merged_board.cross_page_designators
    assert merged_board.placement_pin_view == {}
    assert merged_board.duplicate_placement_flags == {}
    assert placement_pin_view_summary(merged_board) is None
    assert placement_pin_view_summary(merged) is None


def test_cbb_block_port_truncation_is_not_mixed_into_placement_view(tmp_path):
    block_sym, block_part = "2222222222222222", "3333333333333333"
    src_cbb = "55" * 32
    lines = _base_docs() + _symbol_doc(
        block_sym, [("1", -10.0, 0.0)], part_id=block_part,
        title="CBB BLOCK", doc_type=17, source="4444444444444444|" + src_cbb,
    ) + _page_head("p1")
    lines += _wire("w-blk", 90.0, 100.0, 140.0, 100.0, "NRST_BLK")
    lines += _place("blk1", designator="CBB1", symbol=block_sym, part_id=block_part, x=100.0, y=100.0)
    lines += _isolated_2pin_part("rb1", "RB", 140.0, 100.0, "NRST_BLK", "RB_2")
    lines += _isolated_2pin_part("r5a", "R5", 400.0, 100.0, "R5_KEEP_NET", "R5_K2")
    lines += _isolated_2pin_part("r5b", "R5", 600.0, 100.0, "R5_DROP_NET", "R5_D2")
    path = _write_epro2(tmp_path, "cbb_block.epro2", lines)
    model = build_schematic_model(path)

    assert model.unproven_reason("NRST_BLK")[0] == TRUNCATED_BY_BLOCK_PORT
    assert set(model.placement_pin_view) == {"R5"}
    assert "CBB1" not in model.components
    assert len(model.placement_pin_view["R5"]) == 2
    assert _pin_map(model.placement_pin_view["R5"][1]) == {"1": "R5_DROP_NET", "2": "R5_D2"}


# --------------------------------------------------------------------------
# I5 + tracked public fixture cross-check
# --------------------------------------------------------------------------


def test_i5_json_roundtrip_closed_keys_and_schema_accepts_real_report(tmp_path, monkeypatch):
    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    path = _three_copy_board(tmp_path)
    model = build_schematic_model(path)
    raw_round = json.loads(json.dumps(model.placement_pin_view, sort_keys=True, ensure_ascii=False))
    assert raw_round == model.placement_pin_view
    s = placement_pin_view_summary(model)
    assert json.loads(json.dumps(s, ensure_ascii=False)) == s
    _assert_summary_conservation(s)

    out = tmp_path / "schema_out"
    cli.main(["checkup", "--file", str(path), "--out", str(out)])
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert validate(report, SCHEMA) == []
    _assert_summary_conservation(report["board_report"]["placementPinView"])


def test_tracked_dcdc_fixture_recovers_all_four_100nf_placements_without_pollution():
    model = build_schematic_model(DCDC)
    assert model.duplicate_designators == ["100NF", "10UF"]
    assert set(model.placement_pin_view) == {"100NF", "10UF"}
    v = model.placement_pin_view["100NF"]
    assert len(v) == 4
    assert [i["instanceKey"] for i in v] == ["gge11", "gge15", "gge21", "gge22"]
    assert [i["inNetPins"] for i in v] == [True, False, False, False]
    assert [_pin_map(i) for i in v] == [
        {"1": "GND", "2": "+12V"},
        {"1": "NET1", "2": "NET2"},
        {"1": "VCC", "2": "GND"},
        {"1": "VCCA", "2": "GND"},
    ]
    for name in ("NET1", "VCC", "VCCA"):
        assert ("100NF", "1") not in model.nets[name].pins
        assert name in model.unproven_nets
        assert model.unproven_reason(name)[0] == TRUNCATED_BY_DESIGNATOR
    assert ("100NF", "1") in model.nets["GND"].pins
    assert _multi_net_members(model) == {}
    s = placement_pin_view_summary(model)
    _assert_summary_conservation(s)
    assert s["placementCount"] == 6
    other = build_project_model(FIXTURES / "ProPrj_CH340G_2026-09-13.epro2")
    for board in other.boards:
        expected_keys = set(board.duplicate_designators) | set(board.cross_page_designators)
        assert set(board.placement_pin_view) <= expected_keys
        for d, items in board.placement_pin_view.items():
            assert len(items) >= 2
            assert len({i["instanceKey"] for i in items}) == len(items)
            assert [i["inNetPins"] for i in items][0] is True
            assert sum(i["inNetPins"] for i in items) == 1
