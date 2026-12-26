"""Offline regression tests for fix-audit-1226 (GAP-15 / GAP-16 in audit_esch2_page).

Pure offline record-stream tests: no .esch2 container is written, no bridge or
daemon or lceda-pro.exe is touched, and network access is forbidden per test.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from boardwise.engines import eprj3gen as gen
from test_eprj3gen import _attr, _net_label, _page, _rec, _resistor, _wire


@pytest.fixture(autouse=True)
def _offline_no_daemon(monkeypatch, tmp_path):
    import socket

    monkeypatch.setenv("BOARDWISE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("BOARDWISE_NO_AUTO_DAEMON", "1")

    def _no_connect(*args, **kwargs):
        raise AssertionError("audit tests are offline and must not open sockets")

    monkeypatch.setattr(socket.socket, "connect", _no_connect)
    monkeypatch.setattr(socket, "create_connection", _no_connect)


SHEET_NO_TB = [
    _attr("sw", "", "Width", "1200"),
    _attr("sh", "", "Height", "700"),
    _attr("stb", "", "Title Block", "0"),
]
SHEET_TB_BR = [
    _attr("sw", "", "Width", "1200"),
    _attr("sh", "", "Height", "700"),
    _attr("sb", "", "Border", "1"),
    _attr("sbl", "", "Blade Width", "10"),
    _attr("stb", "", "Title Block", "1"),
    _attr("stp", "", "Title Block Position", "3"),
]


def _codes(audit: dict) -> list[str]:
    return [i["code"] for i in audit["issues"]]


def _object_ids(audit: dict, code: str) -> set[str]:
    return {i["objectId"] for i in audit["issues"] if i["code"] == code}


def _junction(jid: str, x: float, y: float) -> str:
    return _rec({"type": "JUNCTION", "id": jid}, {"x": x, "y": y})


# ---------------------------------------------------------------------------
# GAP-15: sheet / title-block canvas box vs record coordinates
# ---------------------------------------------------------------------------


def test_gap15_negative_y_inside_sheet_is_clean_without_title_block():
    text = _page([
        *_resistor("c1", "R1", 200, -300),
        *_resistor("c2", "R2", 500, -600),
        *_wire("w1", [(160, -300, 200, -300)]),
        *_wire("w2", [(460, -600, 500, -600)]),
        _net_label("l1", "w1", "SIG", 180, -340),
    ], sheet=SHEET_NO_TB)
    audit = gen.audit_esch2_page(text, expected_nets={"SIG": ["R1.1"]})
    codes = _codes(audit)
    assert "outside-sheet" not in codes, audit["issues"]
    assert "text-outside-sheet" not in codes, audit["issues"]
    assert "title-block-intrusion" not in codes and "text-in-title-block" not in codes
    assert audit["summary"]["sheet"]["width"] == 1200
    assert audit["summary"]["sheet"]["height"] == 700
    assert audit["summary"]["sheet"]["titleBlockBox"] is None
    assert audit["ok"] is True, audit["issues"]


def test_gap15_tracked_synth_fixture_negative_y_has_no_false_outside():
    fixture = Path(__file__).resolve().parent / "fixtures" / "eprj3_synth" / "sch" / "Schematic1" / "P1.esch2"
    text = fixture.read_text(encoding="utf-8")
    before = text
    audit = gen.audit_esch2_page(text, sheet_attrs={"Width": "1200", "Height": "700", "Title Block": "0"})
    assert text == before
    codes = _codes(audit)
    assert "outside-sheet" not in codes, [i for i in audit["issues"] if i["code"] == "outside-sheet"]
    assert "text-outside-sheet" not in codes, audit["issues"]
    # Unrelated pre-existing fixture findings are still reported (not masked).
    assert "flag-name-attr-missing" in codes


def test_gap15_negative_y_outside_sheet_still_detected():
    text = _page([
        *_resistor("c1", "R_in1", 200, -300),
        *_resistor("c2", "R_in2", 500, -500),
        *_wire("w1", [(200, -300, 240, -300)]),
        *_wire("w2", [(500, -500, 540, -500)]),
        *_resistor("c3", "R_below", 600, -760),
        *_resistor("c4", "R_above", 800, 60),
        *_wire("w_out", [(1100, -400, 1250, -400)]),
        _net_label("l_out", "", "FAR_OUT", 700, -740),
    ], sheet=SHEET_NO_TB)
    audit = gen.audit_esch2_page(text)
    out_ids = _object_ids(audit, "outside-sheet")
    assert {"R_below", "R_above", "wire:w_out"} <= out_ids, audit["issues"]
    assert "R_in1" not in out_ids and "R_in2" not in out_ids and "wire:w1" not in out_ids
    assert "text-outside-sheet" in _codes(audit)
    assert audit["ok"] is False
    assert any("(0.0, -700.0, 1200.0, 0.0)" in i["message"]
               for i in audit["issues"] if i["code"] == "outside-sheet"), audit["issues"]


def test_gap15_negative_y_title_block_intrusion_detected():
    text = _page([
        *_resistor("c1", "R_in", 200, -300),
        *_resistor("c9", "R_tb", 600, -100),
        *_wire("w_tb", [(650, -120, 760, -120)]),
        _net_label("l_tb", "w_tb", "TB_SIG", 700, -160),
    ], sheet=SHEET_TB_BR)
    audit = gen.audit_esch2_page(text)
    tb_ids = _object_ids(audit, "title-block-intrusion")
    assert "R_tb" in tb_ids, audit["issues"]
    assert "wire:w_tb" in tb_ids, audit["issues"]
    assert "R_in" not in tb_ids and "wire:w_tb" in tb_ids
    assert any(i["code"] == "text-in-title-block" and i["where"] == "net-label" for i in audit["issues"])
    assert "R_tb" not in _object_ids(audit, "outside-sheet")
    assert audit["summary"]["sheet"]["titleBlockBox"] == [490.0, -190.0, 1190.0, -10.0]
    assert audit["ok"] is False


def test_gap15_negative_y_title_block_clearance_negative_control():
    # Strictly outside record title box (490, -190, 1190, -10) but inside sheet.
    text = _page([
        *_resistor("c1", "R_below_tb", 600, -240),
        *_resistor("c2", "R_left_tb", 400, -100),
        *_wire("w_ok", [(500, -240, 560, -240)]),
        _net_label("l_ok", "w_ok", "SAFE", 520, -280),
    ], sheet=SHEET_TB_BR)
    audit = gen.audit_esch2_page(text)
    codes = _codes(audit)
    assert "title-block-intrusion" not in codes and "text-in-title-block" not in codes, audit["issues"]
    assert "outside-sheet" not in codes and "text-outside-sheet" not in codes, audit["issues"]
    assert audit["summary"]["sheet"]["titleBlockBox"] == [490.0, -190.0, 1190.0, -10.0]
    assert audit["ok"] is True, audit["issues"]


def test_gap15_no_title_block_declared_means_no_title_keepout():
    text = _page([
        *_resistor("c1", "R_ref", 200, -300),
        *_resistor("c2", "R_corner", 600, -100),
    ], sheet=SHEET_NO_TB)
    audit = gen.audit_esch2_page(text)
    assert "title-block-intrusion" not in _codes(audit)
    assert "text-in-title-block" not in _codes(audit)
    assert audit["summary"]["sheet"]["titleBlockBox"] is None
    assert audit["ok"] is True, audit["issues"]


# ---------------------------------------------------------------------------
# GAP-16: internal T / JUNCTION span contacts (positive and negative controls)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("with_junction", [False, True], ids=["no-junction-record", "with-junction-record"])
def test_gap16_internal_t_single_unsplit_trunk_connects(with_junction):
    body = [
        *_resistor("c1", "R1", 300, 350),
        *_resistor("c2", "R2", 200, 200),
        *_wire("wgT", [(200, 200, 200, 450), (200, 350, 300, 350)]),
        _net_label("l1", "wgT", "VCC_3V3", 280, 390),
    ]
    if with_junction:
        body.append(_junction("j-t", 200, 350))
    audit = gen.audit_esch2_page(_page(body, sheet=SHEET_NO_TB), expected_nets={"VCC_3V3": ["R1.1", "R2.1"]})
    assert "net-member-mismatch" not in _codes(audit), audit["issues"]
    assert audit["summary"]["nets"]["VCC_3V3"] == ["R1.1", "R2.1"]
    assert audit["ok"] is True, audit["issues"]


def test_gap16_cross_group_t_requires_junction():
    common = [
        *_resistor("c1", "R1", 300, 350),
        *_resistor("c2", "R2", 200, 200),
        *_wire("wgA", [(200, 200, 200, 450)]),
        *_wire("wgB", [(200, 350, 300, 350)]),
    ]
    # Positive: explicit JUNCTION at the cross-group T point joins both groups.
    dotted = _page([
        *common,
        _net_label("l1", "wgA", "VCC_3V3", 280, 390),
        _junction("j-ct", 200, 350),
    ], sheet=SHEET_NO_TB)
    a_dot = gen.audit_esch2_page(dotted, expected_nets={"VCC_3V3": ["R1.1", "R2.1"]})
    assert "net-member-mismatch" not in _codes(a_dot), a_dot["issues"]
    assert a_dot["summary"]["nets"]["VCC_3V3"] == ["R1.1", "R2.1"]
    assert a_dot["ok"] is True, a_dot["issues"]
    # Negative control (must judge FAIL): same cross-group T without JUNCTION stays separate.
    plain = _page([*common, _net_label("l1", "wgA", "VCC", 280, 390)], sheet=SHEET_NO_TB)
    a_plain = gen.audit_esch2_page(plain, expected_nets={"VCC": ["R1.1", "R2.1"]})
    assert a_plain["summary"]["nets"]["VCC"] == ["R2.1"]
    assert a_plain["ok"] is False and "net-member-mismatch" in _codes(a_plain)


def test_gap16_pin_on_trunk_interior_requires_junction():
    common = [
        *_resistor("c1", "R1", 200, 350),
        *_resistor("c2", "R2", 200, 200),
        *_wire("wgA", [(200, 200, 200, 450)]),
    ]
    # Positive: explicit JUNCTION at the pin tip on trunk interior joins the pin to trunk.
    dotted = _page([*common, _net_label("l1", "wgA", "VCC", 280, 400), _junction("j-pin", 200, 350)], sheet=SHEET_NO_TB)
    a_dot = gen.audit_esch2_page(dotted, expected_nets={"VCC": ["R1.1", "R2.1"]})
    assert a_dot["summary"]["nets"]["VCC"] == ["R1.1", "R2.1"], a_dot["issues"]
    assert a_dot["ok"] is True, a_dot["issues"]
    # Negative control (must judge FAIL): bare pin tip on wire interior without JUNCTION does not join.
    plain = _page([*common, _net_label("l1", "wgA", "VCC", 280, 400)], sheet=SHEET_NO_TB)
    a_plain = gen.audit_esch2_page(plain, expected_nets={"VCC": ["R1.1", "R2.1"]})
    assert a_plain["summary"]["nets"]["VCC"] == ["R2.1"]
    assert a_plain["ok"] is False and "net-member-mismatch" in _codes(a_plain)


def test_gap16_explicit_junction_connects_x_crossing_interior():
    body = [
        *_resistor("c1", "R1", 300, 300),
        *_resistor("c2", "R2", 200, 200),
        *_wire("wgH", [(100, 300, 300, 300)]),
        *_wire("wgV", [(200, 200, 200, 400)]),
        _net_label("l1", "wgH", "VCC", 280, 320),
        _junction("j-x", 200, 300),
    ]
    audit = gen.audit_esch2_page(_page(body, sheet=SHEET_NO_TB), expected_nets={"VCC": ["R1.1", "R2.1"]})
    assert "net-member-mismatch" not in _codes(audit), audit["issues"]
    assert audit["summary"]["nets"]["VCC"] == ["R1.1", "R2.1"]
    assert audit["ok"] is True, audit["issues"]


def test_gap16_pure_x_crossing_without_junction_does_not_short():
    body = [
        *_resistor("c1", "R1", 300, 300),
        *_resistor("c2", "R2", 200, 200),
        *_wire("wgH", [(100, 300, 300, 300)]),
        *_wire("wgV", [(200, 200, 200, 400)]),
        _net_label("l_h", "wgH", "VCC", 280, 330),
        _net_label("l_v", "wgV", "GND", 150, 250),
    ]
    text = _page(body, sheet=SHEET_NO_TB)
    audit = gen.audit_esch2_page(text, expected_nets={"VCC": ["R1.1"], "GND": ["R2.1"]})
    assert audit["summary"]["nets"]["VCC"] == ["R1.1"], audit["summary"]["nets"]
    assert audit["summary"]["nets"]["GND"] == ["R2.1"], audit["summary"]["nets"]
    assert "net-name-conflict" not in _codes(audit)
    assert audit["ok"] is True, audit["issues"]
    # Negative control (must judge FAIL): expecting the crossing to short nets fails.
    wrong = gen.audit_esch2_page(text, expected_nets={"VCC": ["R1.1", "R2.1"]})
    assert wrong["ok"] is False and "net-member-mismatch" in _codes(wrong)


@pytest.mark.parametrize("kind", ["t_junction", "junction_x"])
def test_gap16_net_name_conflict_still_detected(kind):
    if kind == "t_junction":
        body = [
            *_resistor("c1", "R1", 300, 350),
            *_resistor("c2", "R2", 200, 200),
            *_wire("wgA", [(200, 200, 200, 450)]),
            *_wire("wgB", [(200, 350, 300, 350)]),
            _net_label("l_v", "wgA", "VCC", 160, 390),
            _net_label("l_g", "wgB", "GND", 260, 320),
            _junction("j-tc", 200, 350),
        ]
    else:
        body = [
            *_resistor("c1", "R1", 300, 300),
            *_resistor("c2", "R2", 200, 200),
            *_wire("wgH", [(100, 300, 300, 300)]),
            *_wire("wgV", [(200, 200, 200, 400)]),
            _net_label("l_v", "wgH", "VCC", 280, 330),
            _net_label("l_g", "wgV", "GND", 150, 250),
            _junction("j-x", 200, 300),
        ]
    audit = gen.audit_esch2_page(_page(body, sheet=SHEET_NO_TB))
    assert "net-name-conflict" in _codes(audit), audit["issues"]
    assert audit["ok"] is False


@pytest.mark.parametrize("with_junction", [False, True], ids=["no-junction-record", "with-junction-record"])
def test_gap16_negative_y_internal_t_with_record_sheet(with_junction):
    body = [
        *_resistor("c1", "R1", 300, -350),
        *_resistor("c2", "R2", 200, -200),
        *_wire("wgT", [(200, -200, 200, -450), (200, -350, 300, -350)]),
        _net_label("l1", "wgT", "VCC_3V3", 280, -390),
    ]
    if with_junction:
        body.append(_junction("j-tn", 200, -350))
    audit = gen.audit_esch2_page(_page(body, sheet=SHEET_NO_TB), expected_nets={"VCC_3V3": ["R1.1", "R2.1"]})
    assert "outside-sheet" not in _codes(audit), audit["issues"]
    assert "net-member-mismatch" not in _codes(audit), audit["issues"]
    assert audit["summary"]["nets"]["VCC_3V3"] == ["R1.1", "R2.1"]
    assert audit["ok"] is True, audit["issues"]
