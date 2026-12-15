"""M1 power-path review: fresh synthetic ENET boards, public results only.

No held-out input is read here. Every board is built in this file and goes
through ``power_review(model)`` or the real ``review`` / ``checkup`` CLI.
The assertions pin protection claims (series / bypass), independent single
opens, sibling and dangling branches, assembly states, board separation and
the evidence gaps that must stop a definite verdict.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from boardwise import cli
from boardwise.core.model import BoardModel, BoardRef, ProjectModel
from boardwise.engines.powerreview import power_headline, power_review
from boardwise.parsers.enet import enet_dict_to_model


def _part(ref: str, pins: dict[str, tuple[str, str]], *, value: str | None = None,
          props: dict[str, str] | None = None) -> dict:
    declared = {"Designator": ref}
    if value is not None:
        declared["Value"] = value
    if props:
        declared.update(props)
    return {
        "props": declared,
        "pinInfoMap": {
            number: {"net": net, "name": name} for number, (net, name) in pins.items()
        },
    }


def _two(ref: str, a: str, b: str, value: str | None = None,
         props: dict[str, str] | None = None) -> dict:
    return _part(ref, {"1": (a, "1"), "2": (b, "2")}, value=value, props=props)


def _source(ref: str = "J1") -> dict:
    return _part(ref, {"1": ("VIN", "VIN"), "2": ("GND", "GND")}, value="Supply")


def _ic(ref: str = "U1", supply_net: str = "VDD") -> dict:
    """Four-pin IC: only pin 1 (VDD) is a supply input, so it is a load."""
    return _part(
        ref,
        {
            "1": (supply_net, "VDD"),
            "2": ("GND", "GND"),
            "3": (f"{ref}_OUT", "OUT"),
            "4": (f"{ref}_EN", "EN"),
        },
        value="MCU",
    )


def _fuse(ref: str = "F1", a: str = "VIN", b: str = "VDD") -> dict:
    return _two(ref, a, b, "Fuse")


def _zero(ref: str, a: str, b: str) -> dict:
    return _two(ref, a, b, "0R")


def _jumper(ref: str, a: str, b: str) -> dict:
    return _two(ref, a, b, "Jumper")


def _doc(*parts: dict) -> dict:
    return {
        "version": "1.0",
        "components": {part["props"]["Designator"]: part for part in parts},
    }


def _model(*parts: dict, **attrs):
    model = enet_dict_to_model(_doc(*parts))
    for name, value in attrs.items():
        setattr(model, name, value)
    return model


def _write_enet(path: Path, *parts: dict) -> Path:
    path.write_text(json.dumps(_doc(*parts), ensure_ascii=False), encoding="utf-8")
    return path


def _only(report: dict, *, source: str = "J1.1", load: str = "U1.1") -> dict:
    matches = [
        path
        for board in report["boards"]
        for path in board["paths"]
        if path["source"] == source and path["load"] == load
    ]
    assert len(matches) == 1, matches
    return matches[0]


def _refs(reading: dict) -> list[str]:
    return [step["ref"] for step in reading["steps"]]


# --- causal graph judgements ------------------------------------------------


def test_series_fuse_is_claimed_as_series_with_one_open_loss() -> None:
    report = power_review(_model(_source(), _ic(), _fuse()))
    assert report["schema"] == "boardwise.powerReview/1"
    board = report["boards"][0]
    assert [(x["pin"], x["net"], x["certain"]) for x in board["sources"]] == [
        ("J1.1", "VIN", True)
    ]
    assert [(x["pin"], x["net"], x["certain"]) for x in board["loads"]] == [
        ("U1.1", "VDD", True)
    ]
    path = _only(report)
    assert path["before"]["status"] == "reachable"
    assert path["before"]["nets"] == ["VIN", "VDD"]
    assert _refs(path["before"]) == ["F1"]
    assert path["protections"] == {"F1": "series"}
    assert path["faults"]["F1"]["impact"] == "lost"
    assert path["faults"]["F1"]["after"]["status"] == "absent"
    assert path["state"] == "assessed" and path["gaps"] == []
    assert report["summary"] == {
        "sources": 1, "loads": 1, "fuses": 1, "paths": 1,
        "bypasses": 0, "unknown": 0, "rejected": 0, "unresolved": 0, "questions": 0,
    }
    assert "旁路 0 项" in power_headline(report)


def test_parallel_zero_ohm_makes_the_fuse_open_retain_the_path() -> None:
    report = power_review(_model(_source(), _ic(), _fuse(), _zero("R1", "VIN", "VDD")))
    board = report["boards"][0]
    assert [link["ref"] for link in board["links"]] == ["F1", "R1"]
    path = _only(report)
    assert path["protections"] == {"F1": "bypass"}
    assert path["faults"]["F1"]["impact"] == "retained"
    assert path["faults"]["F1"]["after"]["status"] == "reachable"
    assert _refs(path["faults"]["F1"]["after"]) == ["R1"]
    assert report["summary"]["bypasses"] == 1
    assert report["summary"]["unknown"] == 0
    assert "优先核对" in power_headline(report) and "F1" in power_headline(report)


def test_parallel_fuse_sibling_is_not_implicated_in_u1_path() -> None:
    report = power_review(
        _model(
            _source(),
            _ic("U1", "A"),
            _ic("U2", "B"),
            _fuse("F1", "VIN", "A"),
            _fuse("F2", "VIN", "B"),
        )
    )
    assert report["summary"]["paths"] == 2
    u1 = _only(report, load="U1.1")
    u2 = _only(report, source="J1.1", load="U2.1")
    assert u1["protections"] == {"F1": "series"}
    assert u2["protections"] == {"F2": "series"}
    assert _refs(u1["before"]) == ["F1"]
    assert _refs(u2["before"]) == ["F2"]
    # F2 is in the same electrical region as U1, but opening it does not
    # affect U1's path. It must not be reported as one of U1's protections.
    assert u1["faults"]["F2"]["impact"] == "retained"
    assert u1["faults"]["F2"]["after"]["status"] == "reachable"
    assert u2["faults"]["F1"]["impact"] == "retained"
    assert u2["faults"]["F1"]["after"]["status"] == "reachable"
    assert report["summary"]["bypasses"] == 0


def test_main_branch_loads_open_independently_after_the_shared_fuse() -> None:
    report = power_review(
        _model(
            _source(),
            _ic("U1", "A"),
            _ic("U2", "B"),
            _fuse("F1", "VIN", "BUS"),
            _zero("R1", "BUS", "A"),
            _zero("R2", "BUS", "B"),
        )
    )
    assert report["summary"]["paths"] == 2
    u1 = _only(report, load="U1.1")
    u2 = _only(report, source="J1.1", load="U2.1")
    assert _refs(u1["before"]) == ["F1", "R1"]
    assert _refs(u2["before"]) == ["F1", "R2"]
    assert u1["protections"] == {"F1": "series"}
    assert u2["protections"] == {"F1": "series"}
    # Opening each load's own branch link kills only that load; the other
    # load stays reachable, while opening the shared fuse kills both.
    assert u1["faults"]["R1"]["impact"] == "lost"
    assert u1["faults"]["R1"]["after"]["status"] == "absent"
    assert u2["faults"]["R1"]["impact"] == "retained"
    assert u2["faults"]["R1"]["after"]["status"] == "reachable"
    assert u1["faults"]["R2"]["impact"] == "retained"
    assert u2["faults"]["R2"]["impact"] == "lost"
    assert u1["faults"]["F1"]["impact"] == "lost"
    assert u2["faults"]["F1"]["impact"] == "lost"


def test_unknown_jumper_on_the_route_is_asked_and_blocks_a_definite_claim() -> None:
    report = power_review(
        _model(_source(), _ic(), _fuse(), _jumper("JP1", "VIN", "VDD"))
    )
    board = report["boards"][0]
    path = _only(report)
    assert path["state"] == "partial"
    assert "states.JP1" in path["gaps"]
    assert path["protections"] == {"F1": "unknown"}
    assert [item["target"] for item in board["questions"]] == ["JP1"]
    assert report["summary"]["unknown"] == 1


def test_off_route_unknown_jumper_and_dangling_fuse_are_not_asked() -> None:
    report = power_review(
        _model(
            _source(),
            _ic(),
            _fuse("F1", "VIN", "VDD"),
            _fuse("F2", "VIN", "SPARE"),
            _jumper("JP1", "VIN", "ALT"),
        )
    )
    board = report["boards"][0]
    assert [link["ref"] for link in board["links"]] == ["F1", "F2", "JP1"]
    path = _only(report)
    assert path["protections"] == {"F1": "series"}
    assert path["state"] == "assessed" and path["gaps"] == []
    assert board["questions"] == []
    assert report["summary"]["unknown"] == 0


def test_dnp_fuse_is_open_and_is_not_a_bypass() -> None:
    dnp = _two("F2", "VIN", "VDD", "Fuse", {"DNP": "true"})
    report = power_review(_model(_source(), _ic(), _fuse("F1", "VIN", "VDD"), dnp))
    board = report["boards"][0]
    assert {link["ref"]: link["state"] for link in board["links"]} == {
        "F1": "closed",
        "F2": "open",
    }
    path = _only(report)
    assert path["protections"] == {"F1": "series"}
    assert path["faults"]["F1"]["after"]["status"] == "absent"
    assert report["summary"]["bypasses"] == 0


def test_capacitor_across_the_fuse_does_not_bypass_it() -> None:
    report = power_review(
        _model(
            _source(),
            _ic(),
            _fuse("F1", "VIN", "VDD"),
            _two("C1", "VIN", "VDD", "100nF"),
        )
    )
    board = report["boards"][0]
    assert "C1" not in [link["ref"] for link in board["links"]]
    path = _only(report)
    assert path["protections"] == {"F1": "series"}
    assert path["faults"]["F1"]["after"]["status"] == "absent"
    assert report["summary"]["bypasses"] == 0


# --- project scope and evidence gaps ---------------------------------------


def test_same_named_nets_on_two_boards_are_not_joined() -> None:
    def board(uuid: str, title: str, source: str, load: str, fuse: str) -> BoardModel:
        model = _model(_source(source), _ic(load, "VDD"), _fuse(fuse, "VIN", "VDD"))
        return BoardModel(
            components=model.components,
            nets=model.nets,
            board=BoardRef(uuid=uuid, title=title, page_uuids=()),
        )

    project = ProjectModel(
        boards=[
            board("u-a", "Board A", "J1", "U1", "F1"),
            board("u-b", "Board B", "J9", "U9", "F9"),
        ],
        source="in-memory",
    )
    report = power_review(project)
    assert [b["board"] for b in report["boards"]] == ["Board A", "Board B"]
    assert [b["boardUuid"] for b in report["boards"]] == ["u-a", "u-b"]
    assert report["summary"]["sources"] == 2
    assert report["summary"]["loads"] == 2
    assert report["summary"]["paths"] == 2
    assert report["summary"]["bypasses"] == 0
    owned = [("F1", "F9", "J1.1"), ("F9", "F1", "J9.1")]
    for board_result, (own, other, source_pin) in zip(report["boards"], owned):
        assert len(board_result["paths"]) == 1
        path = board_result["paths"][0]
        assert path["source"] == source_pin
        assert path["protections"] == {own: "series"}
        assert other not in path["protections"]


@pytest.mark.parametrize("unproven", ["VIN", "VDD"])
def test_unproven_net_is_reported_as_a_gap_not_a_path(unproven: str) -> None:
    model = _model(_source(), _ic(), _fuse("F1", "VIN", "VDD"))
    model.unproven_nets = {unproven: ("welded-by-name",)}
    report = power_review(model)
    board = report["boards"][0]
    assert board["paths"] == []
    assert report["summary"]["paths"] == 0
    assert report["summary"]["fuses"] == 0
    assert any("未证" in gap for gap in board["unresolved"])


@pytest.mark.parametrize("ref", ["F1", "U1"])
def test_duplicate_designator_never_yields_a_power_path(ref: str) -> None:
    model = _model(_source(), _ic(), _fuse("F1", "VIN", "VDD"))
    model.duplicate_designators = [ref]
    report = power_review(model)
    board = report["boards"][0]
    assert board["paths"] == []
    assert report["summary"]["paths"] == 0
    assert any("重复" in gap for gap in board["unresolved"])


# --- real CLI reports -------------------------------------------------------


def test_review_and_checkup_json_and_markdown_share_power_evidence(
    tmp_path: Path, capsys
) -> None:
    netlist = _write_enet(
        tmp_path / "bypass.enet",
        _source(), _ic(), _fuse("F1", "VIN", "VDD"), _zero("R1", "VIN", "VDD"),
    )
    review_dir = tmp_path / "review"
    review_dir.mkdir()
    review_json = review_dir / "report.json"
    review_md = review_dir / "report.md"
    code = cli.main(
        ["review", str(netlist), "--json", str(review_json), "--md", str(review_md)]
    )
    review_stdout = capsys.readouterr().out
    assert code in (0, 1), review_stdout
    review_report = json.loads(review_json.read_text(encoding="utf-8"))
    review_text = review_md.read_text(encoding="utf-8")
    assert review_report["power_paths"]["schema"] == "boardwise.powerReview/1"
    assert review_report["power_paths"]["summary"]["bypasses"] == 1
    assert "供电路径" in review_stdout and "优先核对" in review_stdout
    assert "## 供电路径与单点开路" in review_text
    assert "存在旁路，开路后仍连通" in review_text

    checkup_dir = tmp_path / "checkup"
    checkup_code = cli.main(
        ["checkup", "--file", str(netlist), "--out", str(checkup_dir)]
    )
    capsys.readouterr()
    assert checkup_code in (0, 1, 3)
    checkup_report = json.loads((checkup_dir / "report.json").read_text(encoding="utf-8"))
    checkup_text = (checkup_dir / "report.md").read_text(encoding="utf-8")
    assert checkup_report["power_paths"] == review_report["power_paths"]
    assert "## 供电路径与单点开路" in checkup_text
    assert "存在旁路，开路后仍连通" in checkup_text


def test_cli_without_power_evidence_keeps_the_old_json_shape(
    tmp_path: Path, capsys
) -> None:
    parts = (
        _part("J1", {"1": ("SIG", "SIG"), "2": ("GND", "GND")}, value="Header"),
        _part(
            "U1",
            {"1": ("SIG", "IN"), "2": ("GND", "GND"), "3": ("OUT", "OUT")},
            value="OpAmp",
        ),
        _two("R1", "SIG", "GND", "10k"),
        _two("C1", "SIG", "GND", "100nF"),
    )
    assert power_review(_model(*parts)) == {}
    netlist = _write_enet(tmp_path / "signal.enet", *parts)
    review_dir = tmp_path / "review"
    review_dir.mkdir()
    review_json = review_dir / "report.json"
    review_md = review_dir / "report.md"
    code = cli.main(
        ["review", str(netlist), "--json", str(review_json), "--md", str(review_md)]
    )
    review_stdout = capsys.readouterr().out
    assert code in (0, 1), review_stdout
    review_report = json.loads(review_json.read_text(encoding="utf-8"))
    assert "power_paths" not in review_report
    assert "供电路径" not in review_stdout
    assert "供电路径" not in review_md.read_text(encoding="utf-8")

    checkup_dir = tmp_path / "checkup"
    checkup_code = cli.main(
        ["checkup", "--file", str(netlist), "--out", str(checkup_dir)]
    )
    capsys.readouterr()
    assert checkup_code in (0, 1, 3)
    checkup_report = json.loads((checkup_dir / "report.json").read_text(encoding="utf-8"))
    assert "power_paths" not in checkup_report
    assert "供电路径" not in (checkup_dir / "report.md").read_text(encoding="utf-8")
